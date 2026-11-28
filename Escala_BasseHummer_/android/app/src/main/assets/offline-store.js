/* Escala BasseHummer 2.0 — armazenamento offline local.
 * Módulo-base: não substitui a API existente até a integração e os testes finais.
 */
(function (global) {
  'use strict';

  const DB_NAME = 'escala-bassehummer';
  const DB_VERSION = 1;
  const STORES = ['posts', 'employees', 'schedule', 'vacations', 'holidays', 'occurrences', 'shift-swaps', 'meta', 'outbox', 'id-map'];

  // Android WebView pode não expor randomUUID em todos os níveis de API.
  // Prefere getRandomValues (criptograficamente seguro) e mantém fallback compatível.
  function createId() {
    if (global.crypto && typeof global.crypto.randomUUID === 'function') {
      return global.crypto.randomUUID();
    }
    if (global.crypto && typeof global.crypto.getRandomValues === 'function') {
      const bytes = new Uint8Array(16);
      global.crypto.getRandomValues(bytes);
      bytes[6] = (bytes[6] & 0x0f) | 0x40;
      bytes[8] = (bytes[8] & 0x3f) | 0x80;
      return Array.from(bytes, (value, index) => {
        const hex = value.toString(16).padStart(2, '0');
        return [4, 6, 8, 10].includes(index) ? '-' + hex : hex;
      }).join('');
    }
    return 'local-' + Date.now().toString(36) + '-' +
      Math.random().toString(36).slice(2) + '-' +
      Math.random().toString(36).slice(2);
  }

  function openDB() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, DB_VERSION);
      request.onupgradeneeded = () => {
        const db = request.result;
        STORES.forEach(name => {
          if (!db.objectStoreNames.contains(name)) {
            const store = db.createObjectStore(name, { keyPath: name === 'outbox' ? 'opId' : 'key' });
            if (name === 'outbox') store.createIndex('createdAt', 'createdAt');
          }
        });
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  async function transaction(storeNames, mode, action) {
    const db = await openDB();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(storeNames, mode);
      let result;
      try { result = action(tx); } catch (error) { tx.abort(); reject(error); return; }
      tx.oncomplete = () => { db.close(); resolve(result); };
      tx.onerror = tx.onabort = () => { db.close(); reject(tx.error || new Error('Falha no banco local')); };
    });
  }

  function requestValue(request) {
    return new Promise((resolve, reject) => {
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  const api = {
    async put(entity, id, value, serverVersion) {
      if (!STORES.includes(entity) || ['meta', 'outbox', 'id-map'].includes(entity)) throw new Error('Entidade local inválida');
      const key = String(id);
      let record;
      await transaction([entity, 'outbox'], 'readwrite', tx => {
        const records = tx.objectStore(entity);
        const queue = tx.objectStore('outbox');
        const oldRequest = records.get(key);
        const queueRequest = queue.getAll();
        let oldReady = false, queueReady = false, oldRecord = null, queued = [];
        const finish = () => {
          if (!oldReady || !queueReady) return;
          const previous = queued.find(op => op.entity === entity &&
            String(op.localId) === key && op.state === 'pending');
          // Se a chamada não informar versão, mantém a versão conhecida do cache.
          const effectiveVersion = serverVersion !== undefined
            ? serverVersion : (oldRecord ? oldRecord.serverVersion : null);
          record = { key, id, value, serverVersion: effectiveVersion, updatedAt: Date.now(), pending: true };
          records.put(record);
          queue.put({
            opId: previous ? previous.opId : createId(),
            entity, action: 'put', localId: id, payload: value,
            baseVersion: previous ? previous.baseVersion : effectiveVersion,
            createdAt: previous ? previous.createdAt : Date.now(), state: 'pending'
          });
        };
        oldRequest.onsuccess = () => { oldRecord = oldRequest.result || null; oldReady = true; finish(); };
        queueRequest.onsuccess = () => { queued = queueRequest.result; queueReady = true; finish(); };
      });
      return record;
    },

    async remove(entity, id, serverVersion) {
      if (!STORES.includes(entity) || ['meta', 'outbox', 'id-map'].includes(entity)) throw new Error('Entidade local inválida');
      const key = String(id);
      await transaction([entity, 'outbox'], 'readwrite', tx => {
        const records = tx.objectStore(entity);
        const queue = tx.objectStore('outbox');
        const oldRequest = records.get(key);
        const queueRequest = queue.getAll();
        let oldReady = false, queueReady = false, oldRecord = null, queued = [];
        const finish = () => {
          if (!oldReady || !queueReady) return;
          const previous = queued.find(op => op.entity === entity &&
            String(op.localId) === key && op.state === 'pending');
          const effectiveVersion = serverVersion !== undefined
            ? serverVersion : (oldRecord ? oldRecord.serverVersion : null);
          records.delete(key);
          // Registro criado apenas no celular: cancelar a criação evita enviar um
          // cadastro que já foi apagado antes de chegar ao servidor.
          if (previous && previous.action === 'put' &&
              previous.baseVersion == null && effectiveVersion == null) {
            queue.delete(previous.opId);
            return;
          }
          queue.put({
            opId: previous ? previous.opId : createId(),
            entity, action: 'delete', localId: id, payload: null,
            baseVersion: previous ? previous.baseVersion : effectiveVersion,
            createdAt: previous ? previous.createdAt : Date.now(), state: 'pending'
          });
        };
        oldRequest.onsuccess = () => { oldRecord = oldRequest.result || null; oldReady = true; finish(); };
        queueRequest.onsuccess = () => { queued = queueRequest.result; queueReady = true; finish(); };
      });
    },

    async getAll(entity) {
      if (!STORES.includes(entity) || ['meta', 'outbox', 'id-map'].includes(entity)) throw new Error('Entidade local inválida');
      const db = await openDB();
      try { return (await requestValue(db.transaction(entity).objectStore(entity).getAll())).map(row => ({ ...row.value, _local: { pending: row.pending, serverVersion: row.serverVersion } })); }
      finally { db.close(); }
    },

    async pending() {
      const db = await openDB();
      try {
        const rows = await requestValue(db.transaction('outbox').objectStore('outbox').getAll());
        return rows.filter(row => row.entity && row.action && row.state === 'pending').sort((a, b) => a.createdAt - b.createdAt);
      } finally { db.close(); }
    },

    async conflicts() {
      const db = await openDB();
      try {
        const rows = await requestValue(db.transaction('outbox').objectStore('outbox').getAll());
        return rows.filter(row => row.state === 'conflict').sort((a, b) => a.createdAt - b.createdAt);
      } finally { db.close(); }
    },

    async pendingApi() {
      const db = await openDB();
      try {
        const rows = await requestValue(db.transaction('outbox').objectStore('outbox').getAll());
        return rows.filter(row => row.url && row.method && row.state === 'pending')
          .sort((a, b) => a.createdAt - b.createdAt);
      } finally { db.close(); }
    },

    async cacheApi(url, value) {
      const key = 'api:' + url;
      await transaction(['meta'], 'readwrite', tx => tx.objectStore('meta').put({
        key, value, cachedAt: Date.now()
      }));
    },

    async readApiCache(url) {
      const db = await openDB();
      try {
        const row = await requestValue(db.transaction('meta').objectStore('meta').get('api:' + url));
        return row ? { value: row.value, cachedAt: row.cachedAt } : null;
      } finally { db.close(); }
    },

    async enqueueApi(url, method, body) {
      const opId = createId();
      const item = {
        opId, url, method: String(method || 'POST').toUpperCase(),
        body: body == null ? null : body,
        createdAt: Date.now(), state: 'pending'
      };
      await transaction(['outbox'], 'readwrite', tx => tx.objectStore('outbox').put(item));
      return item;
    },

    async markConflict(opId, details) {
      await transaction(['outbox'], 'readwrite', tx => {
        const store = tx.objectStore('outbox');
        const req = store.get(opId);
        req.onsuccess = () => { if (req.result) store.put({ ...req.result, state: 'conflict', conflict: details || null }); };
      });
    },

    async resolveId(entity, id) {
      const db = await openDB();
      try {
        const row = await requestValue(db.transaction('id-map').objectStore('id-map').get(entity + ':' + id));
        return row ? row.serverId : id;
      } finally { db.close(); }
    },

    async idMappings() {
      const db = await openDB();
      try { return await requestValue(db.transaction('id-map').objectStore('id-map').getAll()); }
      finally { db.close(); }
    },

    async acknowledge(opId, serverId, entity, localId) {
      const stores = ['outbox', 'id-map'];
      if (entity && localId !== undefined) {
        STORES.filter(name => !['meta', 'outbox', 'id-map'].includes(name)).forEach(name => stores.push(name));
      }
      await transaction(stores, 'readwrite', tx => {
        tx.objectStore('outbox').delete(opId);
        if (!entity || localId === undefined || serverId === undefined) return;

        tx.objectStore('id-map').put({ key: entity + ':' + localId, localId, serverId, entity });
        const ownStore = tx.objectStore(entity);
        const itemReq = ownStore.get(String(localId));
        itemReq.onsuccess = () => {
          const row = itemReq.result;
          if (row) {
            const value = { ...(row.value || {}), id: serverId };
            ownStore.put({ ...row, key: String(serverId), id: serverId, value, pending: false });
            if (String(serverId) !== String(localId)) ownStore.delete(String(localId));
          }
        };

        // Atualiza referências locais dependentes para que os registros criados
        // offline continuem ligados após o servidor atribuir o ID definitivo.
        const relations = {
          posts: [{ store: 'employees', field: 'post_id' }],
          employees: [
            { store: 'schedule', field: 'employee_id' },
            { store: 'vacations', field: 'employee_id' },
            { store: 'occurrences', field: 'employee_id' },
            { store: 'shift-swaps', field: 'employee_id' }
          ]
        };
        (relations[entity] || []).forEach(({ store, field }) => {
          const target = tx.objectStore(store);
          const req = target.getAll();
          req.onsuccess = () => {
            req.result.forEach(dependent => {
              const value = { ...(dependent.value || {}) };
              if (String(value[field]) !== String(localId)) return;
              value[field] = serverId;
              target.put({ ...dependent, value });
            });
          };
        });

        const queue = tx.objectStore('outbox');
        const queuedReq = queue.getAll();
        queuedReq.onsuccess = () => {
          queuedReq.result.forEach(operation => {
            let dirty = false;
            const updated = { ...operation };
            const remapObject = (value) => {
              if (Array.isArray(value)) return value.map(remapObject);
              if (!value || typeof value !== 'object') return value;
              const changed = {};
              Object.keys(value).forEach(key => {
                const child = value[key];
                if ((relations[entity] || []).some(relation => relation.field === key) &&
                    String(child) === String(localId)) {
                  changed[key] = serverId;
                  dirty = true;
                } else {
                  changed[key] = remapObject(child);
                }
              });
              return changed;
            };
            ['payload', 'body'].forEach(property => {
              if (updated[property] && typeof updated[property] === 'object') {
                updated[property] = remapObject(updated[property]);
              }
            });
            if (typeof updated.url === 'string') {
              const encodedLocal = encodeURIComponent(String(localId));
              if (updated.url.includes(encodedLocal)) {
                updated.url = updated.url.split(encodedLocal).join(encodeURIComponent(String(serverId)));
                dirty = true;
              }
            }
            if (dirty) queue.put(updated);
          });
        };
      });
    }
  };

  global.EscalaOfflineStore = api;
})(window);
