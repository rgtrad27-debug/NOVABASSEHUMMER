from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pathlib import Path
from datetime import date, datetime
import calendar
import sqlite3
import shutil
import socket
import os

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('ESCALA_DATA_DIR', str(BASE / 'data'))).resolve()
DATA.mkdir(exist_ok=True)
DB = DATA / "escala_profissional.db"
app = FastAPI(title="Escala Profissional - Servidor Local", version="2.1.0")
# A interface Android é embarcada no APK (file://) e acessa o servidor pela LAN.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

# Descoberta automática do servidor na rede local (UDP broadcast, porta 8766).
# O aplicativo Android envia um pacote de descoberta e recebe a resposta unicast.
def _start_lan_discovery():
    import threading
    def _listen():
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("0.0.0.0", 8766))
            while True:
                data, addr = sock.recvfrom(1024)
                if data.strip() == b"ESCALA_BASSEHUMMER_DISCOVER":
                    sock.sendto(b"ESCALA_BASSEHUMMER_SERVER:8765", addr)
        except OSError as exc:
            print(f"Descoberta LAN indisponível: {exc}")
        finally:
            sock.close()
    thread = threading.Thread(target=_listen, name="escala-lan-discovery", daemon=True)
    thread.start()

@app.on_event("startup")
def start_lan_discovery():
    _start_lan_discovery()

@app.middleware("http")
async def disable_interface_cache(request, call_next):
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


def conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=10000")
    return c


def easter_sunday(year: int) -> date:
    """Calcula o Domingo de Páscoa pelo algoritmo gregoriano (Meeus/Jones/Butcher)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def holidays_for_year(year: int):
    easter = easter_sunday(year)
    from datetime import timedelta
    fixed = [
        ('Confraternização Universal', date(year, 1, 1)),
        ('Tiradentes', date(year, 4, 21)),
        ('Dia do Trabalho', date(year, 5, 1)),
        ('Independência do Brasil', date(year, 9, 7)),
        ('Nossa Senhora Aparecida', date(year, 10, 12)),
        ('Finados', date(year, 11, 2)),
        ('Proclamação da República', date(year, 11, 15)),
        ('Dia Nacional de Zumbi e da Consciência Negra', date(year, 11, 20)),
        ('Natal', date(year, 12, 25)),
    ]
    movable = [
        ('Carnaval - segunda-feira (ponto facultativo)', easter - timedelta(days=48)),
        ('Carnaval - terça-feira (ponto facultativo)', easter - timedelta(days=47)),
        ('Sexta-feira Santa', easter - timedelta(days=2)),
        ('Páscoa', easter),
        ('Corpus Christi (ponto facultativo)', easter + timedelta(days=60)),
    ]
    return fixed + movable


def ensure_holidays(year: int):
    """Insere no banco os feriados nacionais e datas móveis do ano, sem duplicar cadastros."""
    with conn() as c:
        for name, day in holidays_for_year(year):
            c.execute('INSERT INTO holidays(nome,data) SELECT ?,? WHERE NOT EXISTS (SELECT 1 FROM holidays WHERE nome=? AND data=?)',
                      (name, day.isoformat(), name, day.isoformat()))


PERIOD_START_DAY = 6  # a escala vai do dia 06 do mês até o dia 05 do mês seguinte


def parse_period(mes: str):
    """Interpreta AAAA-MM como o período que começa no dia 06 desse mês."""
    try:
        year, month = map(int, mes.split('-'))
        if month < 1 or month > 12 or year < 1900 or year > 2200: raise ValueError
    except Exception:
        raise HTTPException(400, 'Período inválido. Use AAAA-MM (mês em que a escala começa, no dia 06).')
    return year, month


def period_days(year: int, month: int):
    """Lista de datas ISO de 06/mês até 05/mês seguinte (inclusive)."""
    from datetime import timedelta
    start = date(year, month, PERIOD_START_DAY)
    ny, nm = (year + 1, 1) if month == 12 else (year, month + 1)
    end = date(ny, nm, PERIOD_START_DAY - 1)
    return [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]


def parse_sheet_period(title: str):
    """Lê 'ESCALA DE 06/11/2026 À 05/12/2026' (ou variações) e devolve (início, fim) ou None."""
    import re
    m = re.search(r'(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{2,4})\D{0,40}?(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{2,4})', title or '')
    if not m: return None
    di, mi, yi, df, mf, yf = map(int, m.groups())
    yi = yi + 2000 if yi < 100 else yi
    yf = yf + 2000 if yf < 100 else yf
    try:
        return date(yi, mi, di), date(yf, mf, df)
    except ValueError:
        return None


def period_key_of(day: date):
    """AAAA-MM do período (dia 06 -> dia 05) que contém a data."""
    y, m = day.year, day.month
    if day.day < PERIOD_START_DAY:
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return f'{y:04d}-{m:02d}'


def init_db():
    with conn() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript('''
        CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY, setor TEXT NOT NULL, nome TEXT NOT NULL, descricao TEXT DEFAULT '', ativo INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY, re TEXT, nome TEXT NOT NULL, contato TEXT DEFAULT '', horario TEXT DEFAULT '', escala TEXT DEFAULT '', post_id INTEGER REFERENCES posts(id) ON DELETE SET NULL, ativo INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS holidays(id INTEGER PRIMARY KEY, nome TEXT NOT NULL, data TEXT);
        CREATE TABLE IF NOT EXISTS schedule(id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, data TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Trabalho', observacao TEXT DEFAULT '', UNIQUE(employee_id,data));
        CREATE TABLE IF NOT EXISTS vacations(id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, inicio TEXT NOT NULL, fim TEXT NOT NULL, status TEXT DEFAULT 'Programada', observacao TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS occurrences(id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, tipo TEXT NOT NULL CHECK(tipo IN ('Atestado','Afastamento','Reciclagem','Outros')), inicio TEXT NOT NULL, fim TEXT NOT NULL, observacao TEXT DEFAULT '', criado_em TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS shift_swaps(id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, solicitante_folga TEXT NOT NULL, solicitante_trabalho TEXT NOT NULL, acordo_folga TEXT NOT NULL, acordo_trabalho TEXT NOT NULL, nome_acordo TEXT DEFAULT '', observacao TEXT DEFAULT '', criado_em TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS settings(chave TEXT PRIMARY KEY, valor TEXT);
        CREATE INDEX IF NOT EXISTS idx_schedule_date ON schedule(data);
        CREATE INDEX IF NOT EXISTS idx_employee_post ON employees(post_id,ativo);
        CREATE INDEX IF NOT EXISTS idx_vacations_period ON vacations(inicio,fim);
        CREATE INDEX IF NOT EXISTS idx_occurrences_period ON occurrences(inicio,fim);
        ''')
        cols = {row['name'] for row in c.execute('PRAGMA table_info(posts)')}
        if 'telefone' not in cols:
            c.execute("ALTER TABLE posts ADD COLUMN telefone TEXT DEFAULT ''")
        swap_cols = {row['name'] for row in c.execute('PRAGMA table_info(shift_swaps)')}
        if 'nome_acordo' not in swap_cols:
            c.execute("ALTER TABLE shift_swaps ADD COLUMN nome_acordo TEXT DEFAULT ''")

        occurrence_sql = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='occurrences'").fetchone()
        if occurrence_sql and "'Outros'" not in occurrence_sql['sql']:
            c.execute("ALTER TABLE occurrences RENAME TO occurrences_old")
            c.execute("CREATE TABLE occurrences(id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, tipo TEXT NOT NULL CHECK(tipo IN ('Atestado','Afastamento','Reciclagem','Outros')), inicio TEXT NOT NULL, fim TEXT NOT NULL, observacao TEXT DEFAULT '', criado_em TEXT DEFAULT CURRENT_TIMESTAMP)")
            c.execute("INSERT INTO occurrences(id,employee_id,tipo,inicio,fim,observacao,criado_em) SELECT id,employee_id,tipo,inicio,fim,observacao,criado_em FROM occurrences_old")
            c.execute("DROP TABLE occurrences_old")
            c.execute("CREATE INDEX IF NOT EXISTS idx_occurrences_period ON occurrences(inicio,fim)")
    
        c.execute("INSERT OR IGNORE INTO settings(chave,valor) VALUES('schema_version','4')")
    for holiday_year in range(date.today().year, date.today().year + 6):
        ensure_holidays(holiday_year)


init_db()

class PostIn(BaseModel):
    setor: str = 'BASSE'
    nome: str
    descricao: str = ''
    telefone: str = ''
    ativo: bool = True

class EmployeeIn(BaseModel):
    re: str = ''
    nome: str
    contato: str = ''
    horario: str = ''
    escala: str = ''
    post_id: int | None = None
    ativo: bool = True

class ScheduleIn(BaseModel):
    employee_id: int
    data: str
    status: str = 'Trabalho'
    observacao: str = ''

class VacationIn(BaseModel):
    employee_id: int
    inicio: str
    fim: str
    status: str = 'Programada'
    observacao: str = ''

class HolidayIn(BaseModel):
    nome: str
    data: str = ''

class OccurrenceIn(BaseModel):
    employee_id: int
    tipo: str
    inicio: str
    fim: str = ''
    observacao: str = ''

class ShiftSwapIn(BaseModel):
    employee_id: int
    solicitante_folga: str
    solicitante_trabalho: str
    acordo_folga: str
    acordo_trabalho: str
    nome_acordo: str = ''
    observacao: str = ''


def valid_date(value: str):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise HTTPException(400, 'Data inválida. Use o formato AAAA-MM-DD.')


@app.get('/', response_class=HTMLResponse)
def home():
    return FileResponse(BASE / 'static' / 'index.html')

@app.get('/api/network')
def network_info():
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith('127.'):
                ips.add(ip)
    except OSError:
        pass
    # UDP route discovery returns the active LAN interface without sending traffic.
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(('192.0.2.1', 80))
        ip = probe.getsockname()[0]
        if ip and not ip.startswith('127.'):
            ips.add(ip)
        probe.close()
    except OSError:
        pass
    return {'port':8765,'ips':sorted(ips)}

@app.get('/api/health')
def health():
    with conn() as c:
        counts = {
            'postos': c.execute('SELECT COUNT(*) FROM posts WHERE ativo=1').fetchone()[0],
            'funcionarios': c.execute('SELECT COUNT(*) FROM employees WHERE ativo=1').fetchone()[0],
        }
    return {'ok': True, 'database': DB.name, 'server_time': datetime.now().isoformat(timespec='seconds'), **counts}

@app.get('/api/dashboard')
def dashboard():
    with conn() as c:
        return {
            'postos': c.execute('SELECT COUNT(*) FROM posts WHERE ativo=1').fetchone()[0],
            'funcionarios': c.execute('SELECT COUNT(*) FROM employees WHERE ativo=1').fetchone()[0],
            'feriados': c.execute('SELECT COUNT(*) FROM holidays').fetchone()[0],
            'ferias': c.execute("SELECT COUNT(*) FROM vacations WHERE status!='Cancelada'").fetchone()[0],
        }

@app.get('/api/posts')
def posts():
    with conn() as c:
        return [dict(r) for r in c.execute('''SELECT p.*,
            (SELECT COUNT(*) FROM employees e WHERE e.post_id=p.id AND e.ativo=1) AS total_funcionarios
            FROM posts p ORDER BY setor,nome''')]

@app.post('/api/posts')
def add_post(x: PostIn):
    with conn() as c:
        cur = c.execute('INSERT INTO posts(setor,nome,descricao,telefone,ativo) VALUES(?,?,?,?,?)', (x.setor,x.nome.strip(),x.descricao,x.telefone,int(x.ativo)))
        return {'id': cur.lastrowid}

@app.put('/api/posts/{pid}')
def edit_post(pid: int, x: PostIn):
    with conn() as c:
        cur = c.execute('UPDATE posts SET setor=?,nome=?,descricao=?,telefone=?,ativo=? WHERE id=?', (x.setor,x.nome.strip(),x.descricao,x.telefone,int(x.ativo),pid))
        if not cur.rowcount: raise HTTPException(404, 'Posto não encontrado')
    return {'ok': True}

@app.delete('/api/posts/{pid}')
def del_post(pid: int):
    with conn() as c:
        c.execute('DELETE FROM posts WHERE id=?', (pid,))
    return {'ok': True}

@app.get('/api/employees')
def employees(post_id: int | None = None, incluir_inativos: bool = False):
    with conn() as c:
        q = 'SELECT e.*,p.nome AS posto,p.setor FROM employees e LEFT JOIN posts p ON p.id=e.post_id WHERE 1=1'
        args = []
        if not incluir_inativos: q += ' AND e.ativo=1'
        if post_id: q += ' AND e.post_id=?'; args.append(post_id)
        return [dict(r) for r in c.execute(q+' ORDER BY e.nome', args)]

@app.post('/api/employees')
def add_employee(x: EmployeeIn):
    with conn() as c:
        cur = c.execute('INSERT INTO employees(re,nome,contato,horario,escala,post_id,ativo) VALUES(?,?,?,?,?,?,?)', (x.re.strip(),x.nome.strip(),x.contato,x.horario,x.escala,x.post_id,int(x.ativo)))
        return {'id': cur.lastrowid}

@app.put('/api/employees/{eid}')
def edit_employee(eid: int, x: EmployeeIn):
    with conn() as c:
        cur = c.execute('UPDATE employees SET re=?,nome=?,contato=?,horario=?,escala=?,post_id=?,ativo=? WHERE id=?', (x.re.strip(),x.nome.strip(),x.contato,x.horario,x.escala,x.post_id,int(x.ativo),eid))
        if not cur.rowcount: raise HTTPException(404, 'Funcionário não encontrado')
    return {'ok': True}

@app.delete('/api/employees/{eid}')
def del_employee(eid: int):
    with conn() as c:
        c.execute('UPDATE employees SET ativo=0 WHERE id=?', (eid,))
    return {'ok': True}

@app.get('/api/schedule')
def get_schedule(mes: str):
    year, month = parse_period(mes)
    days = period_days(year, month)
    with conn() as c:
        return [dict(r) for r in c.execute('''SELECT s.*,e.nome,e.re,e.post_id,p.nome AS posto
            FROM schedule s JOIN employees e ON e.id=s.employee_id
            LEFT JOIN posts p ON p.id=e.post_id
            WHERE s.data>=? AND s.data<=? ORDER BY s.data,e.nome''', (days[0], days[-1]))]

@app.get('/api/schedule/grid')
def schedule_grid(mes: str, post_id: int | None = None):
    year, month = parse_period(mes)
    days = period_days(year, month)
    for holiday_year in {int(days[0][:4]), int(days[-1][:4])}:
        ensure_holidays(holiday_year)
    with conn() as c:
        q = '''SELECT e.id,e.re,e.nome,e.horario,e.escala,e.post_id,p.nome AS posto,p.setor
               FROM employees e LEFT JOIN posts p ON p.id=e.post_id WHERE e.ativo=1'''
        args = []
        if post_id:
            q += ' AND e.post_id=?'; args.append(post_id)
        emps = [dict(r) for r in c.execute(q+' ORDER BY p.setor,p.nome,e.nome', args)]
        ids = [e['id'] for e in emps]
        marks = {}
        holidays = {}
        vacations = {}
        if ids:
            marks = {(r['employee_id'],r['data']): {'status':r['status'],'observacao':r['observacao'],'origem':'manual'} for r in c.execute(
                f"SELECT employee_id,data,status,observacao FROM schedule WHERE employee_id IN ({','.join('?' for _ in ids)}) AND data>=? AND data<=?", (*ids,days[0],days[-1]))}
            for r in c.execute('SELECT data,nome FROM holidays WHERE data>=? AND data<=?', (days[0],days[-1])):
                holidays[r['data']] = r['nome']
            for r in c.execute(f"SELECT employee_id,inicio,fim,status FROM vacations WHERE employee_id IN ({','.join('?' for _ in ids)}) AND status!='Cancelada' AND fim>=? AND inicio<=?", (*ids,days[0],days[-1])):
                vacations.setdefault(r['employee_id'], []).append(dict(r))
            occurrences = {}
            for r in c.execute(f"SELECT employee_id,tipo,inicio,fim,observacao FROM occurrences WHERE employee_id IN ({','.join('?' for _ in ids)}) AND fim>=? AND inicio<=?", (*ids,days[0],days[-1])):
                occurrences.setdefault(r['employee_id'], []).append(dict(r))
        else:
            occurrences = {}
        rows = []
        for e in emps:
            cells = []
            for day in days:
                cell = marks.get((e['id'],day))
                if cell is None:
                    occ = next((o for o in occurrences.get(e['id'],[]) if o['inicio'] <= day <= o['fim']), None)
                    vac = next((v for v in vacations.get(e['id'],[]) if v['inicio'] <= day <= v['fim']), None)
                    if occ: cell = {'status':occ['tipo'],'observacao':occ['observacao'] or (occ['inicio']+' a '+occ['fim']),'origem':'ocorrencia'}
                    elif vac: cell = {'status':'Férias','observacao':vac['status'],'origem':'ferias'}
                    elif day in holidays: cell = {'status':'Feriado','observacao':holidays[day],'origem':'feriado'}
                    else: cell = {'status':'','observacao':'','origem':'vazio'}
                cells.append(cell)
            rows.append({**e,'cells':cells})
    return {'mes':mes,'inicio':days[0],'fim':days[-1],'dias':days,'feriados':holidays,'rows':rows}

@app.post('/api/schedule')
def save_schedule(x: ScheduleIn):
    valid_date(x.data)
    if not x.status.strip(): raise HTTPException(400, 'Informe a situação da escala.')
    with conn() as c:
        exists = c.execute('SELECT id FROM employees WHERE id=? AND ativo=1', (x.employee_id,)).fetchone()
        if not exists: raise HTTPException(404, 'Funcionário não encontrado ou inativo')
        # Edição manual deve sempre substituir a marcação existente.
        # A preservação das alterações manuais durante uma reimportação é
        # tratada separadamente no importador, que só atualiza linhas importadas.
        c.execute('''INSERT INTO schedule(employee_id,data,status,observacao) VALUES(?,?,?,?)
            ON CONFLICT(employee_id,data) DO UPDATE SET
                status=excluded.status, observacao=excluded.observacao''',
            (x.employee_id,x.data,x.status.strip(),x.observacao or 'Alterado pelo painel'))
    return {'ok': True}

@app.delete('/api/schedule/{employee_id}/{day}')
def clear_schedule(employee_id: int, day: str):
    valid_date(day)
    with conn() as c:
        c.execute('DELETE FROM schedule WHERE employee_id=? AND data=?', (employee_id,day))
    return {'ok': True}

@app.get('/api/vacations')
def vacations():
    with conn() as c:
        return [dict(r) for r in c.execute('''SELECT v.*,e.nome,e.re,p.nome AS posto FROM vacations v
            JOIN employees e ON e.id=v.employee_id LEFT JOIN posts p ON p.id=e.post_id ORDER BY v.inicio DESC''')]

@app.post('/api/vacations')
def add_vacation(x: VacationIn):
    valid_date(x.inicio); valid_date(x.fim)
    if x.fim < x.inicio: raise HTTPException(400, 'A data final deve ser igual ou posterior à inicial')
    with conn() as c:
        cur = c.execute('INSERT INTO vacations(employee_id,inicio,fim,status,observacao) VALUES(?,?,?,?,?)', (x.employee_id,x.inicio,x.fim,x.status,x.observacao))
        return {'id': cur.lastrowid}

@app.put('/api/vacations/{vid}')
def edit_vacation(vid: int, x: VacationIn):
    valid_date(x.inicio); valid_date(x.fim)
    if x.fim < x.inicio: raise HTTPException(400, 'A data final deve ser igual ou posterior à inicial')
    with conn() as c:
        cur = c.execute('UPDATE vacations SET employee_id=?,inicio=?,fim=?,status=?,observacao=? WHERE id=?', (x.employee_id,x.inicio,x.fim,x.status,x.observacao,vid))
        if not cur.rowcount: raise HTTPException(404, 'Férias não encontradas')
    return {'ok': True}

@app.delete('/api/vacations/{vid}')
def cancel_vacation(vid: int):
    with conn() as c:
        c.execute("UPDATE vacations SET status='Cancelada' WHERE id=?", (vid,))
    return {'ok': True}

@app.get('/api/holidays')
def holidays(year: int | None = None):
    if year is not None:
        if year < 1900 or year > 2200: raise HTTPException(400, 'Ano inválido.')
        ensure_holidays(year)
    with conn() as c:
        if year is None:
            return [dict(r) for r in c.execute('SELECT * FROM holidays ORDER BY data,nome')]
        return [dict(r) for r in c.execute('SELECT * FROM holidays WHERE substr(data,1,4)=? ORDER BY data,nome', (str(year),))]

@app.post('/api/holidays')
def add_holiday(x: HolidayIn):
    if x.data: valid_date(x.data)
    with conn() as c:
        cur = c.execute('INSERT INTO holidays(nome,data) VALUES(?,?)', (x.nome.strip(),x.data))
        return {'id': cur.lastrowid}

@app.delete('/api/holidays/{hid}')
def del_holiday(hid: int):
    with conn() as c:
        c.execute('DELETE FROM holidays WHERE id=?', (hid,))
    return {'ok': True}

@app.get('/api/shift-swaps')
def list_shift_swaps():
    with conn() as c:
        return [dict(r) for r in c.execute('''SELECT s.*,e.nome,e.re,p.nome AS posto FROM shift_swaps s
            JOIN employees e ON e.id=s.employee_id LEFT JOIN posts p ON p.id=e.post_id
            ORDER BY s.criado_em DESC,s.id DESC''')]

def validate_shift_swap(x: ShiftSwapIn):
    for field in (x.solicitante_folga, x.solicitante_trabalho, x.acordo_folga, x.acordo_trabalho):
        valid_date(field)
    if x.solicitante_folga == x.solicitante_trabalho:
        raise HTTPException(400, 'No pedido do solicitante, os dias de folga e trabalho devem ser diferentes.')
    if x.acordo_folga == x.acordo_trabalho:
        raise HTTPException(400, 'No acordo, os dias de folga e trabalho devem ser diferentes.')

@app.post('/api/shift-swaps')
def add_shift_swap(x: ShiftSwapIn):
    validate_shift_swap(x)
    with conn() as c:
        if not c.execute('SELECT id FROM employees WHERE id=? AND ativo=1',(x.employee_id,)).fetchone():
            raise HTTPException(404, 'Funcionário não encontrado ou inativo.')
        cur=c.execute('''INSERT INTO shift_swaps(employee_id,solicitante_folga,solicitante_trabalho,acordo_folga,acordo_trabalho,nome_acordo,observacao)
            VALUES(?,?,?,?,?,?,?)''',(x.employee_id,x.solicitante_folga,x.solicitante_trabalho,x.acordo_folga,x.acordo_trabalho,x.nome_acordo,x.observacao))
        return {'id':cur.lastrowid}

@app.put('/api/shift-swaps/{sid}')
def edit_shift_swap(sid: int, x: ShiftSwapIn):
    validate_shift_swap(x)
    with conn() as c:
        cur=c.execute('''UPDATE shift_swaps SET employee_id=?,solicitante_folga=?,solicitante_trabalho=?,acordo_folga=?,acordo_trabalho=?,nome_acordo=?,observacao=? WHERE id=?''',
            (x.employee_id,x.solicitante_folga,x.solicitante_trabalho,x.acordo_folga,x.acordo_trabalho,x.nome_acordo,x.observacao,sid))
        if not cur.rowcount: raise HTTPException(404,'Troca de folga não encontrada.')
    return {'ok':True}

@app.delete('/api/shift-swaps/{sid}')
def delete_shift_swap(sid: int):
    with conn() as c: c.execute('DELETE FROM shift_swaps WHERE id=?',(sid,))
    return {'ok':True}

@app.get('/api/occurrences')
def list_occurrences():
    with conn() as c:
        return [dict(r) for r in c.execute("""SELECT o.*,e.nome,e.re,p.nome AS posto FROM occurrences o
            JOIN employees e ON e.id=o.employee_id LEFT JOIN posts p ON p.id=e.post_id
            ORDER BY o.inicio DESC,o.id DESC""")]

def occurrence_dates(x: OccurrenceIn):
    valid_date(x.inicio)
    if x.tipo not in ('Atestado','Afastamento','Reciclagem','Outros'):
        raise HTTPException(400, 'Tipo de ocorrência inválido.')
    if x.tipo == 'Reciclagem':
        from datetime import timedelta
        fim = (date.fromisoformat(x.inicio) + timedelta(days=4)).isoformat()
    else:
        fim = x.fim
        valid_date(fim)
    if fim < x.inicio: raise HTTPException(400, 'A data final deve ser igual ou posterior à inicial.')
    return fim

@app.post('/api/occurrences')
def add_occurrence(x: OccurrenceIn):
    fim=occurrence_dates(x)
    with conn() as c:
        if not c.execute('SELECT id FROM employees WHERE id=? AND ativo=1',(x.employee_id,)).fetchone():
            raise HTTPException(404, 'Funcionário não encontrado ou inativo.')
        cur=c.execute('INSERT INTO occurrences(employee_id,tipo,inicio,fim,observacao) VALUES(?,?,?,?,?)',(x.employee_id,x.tipo,x.inicio,fim,x.observacao))
        return {'id':cur.lastrowid,'fim':fim}

@app.put('/api/occurrences/{oid}')
def edit_occurrence(oid: int, x: OccurrenceIn):
    fim=occurrence_dates(x)
    with conn() as c:
        cur=c.execute('UPDATE occurrences SET employee_id=?,tipo=?,inicio=?,fim=?,observacao=? WHERE id=?',(x.employee_id,x.tipo,x.inicio,fim,x.observacao,oid))
        if not cur.rowcount: raise HTTPException(404,'Registro não encontrado.')
    return {'ok':True,'fim':fim}

@app.delete('/api/occurrences/{oid}')
def delete_occurrence(oid: int):
    with conn() as c: c.execute('DELETE FROM occurrences WHERE id=?',(oid,))
    return {'ok':True}

@app.post('/api/import-workbook')
async def import_workbook(file: UploadFile = File(...)):
    suffix = Path(file.filename or '').suffix.lower()
    if suffix not in ('.xlsx', '.xlsm', '.xls'):
        raise HTTPException(400, 'Selecione um arquivo Excel .xls, .xlsx ou .xlsm.')
    tmp = DATA / ('import_temp' + suffix)
    with tmp.open('wb') as out: shutil.copyfileobj(file.file, out)
    try:
        import re
        from datetime import timedelta
        if suffix == '.xls':
            try:
                import xlrd
            except ImportError:
                raise HTTPException(400, 'Para importar .xls, instale a dependência xlrd no servidor e reinicie-o.')
            wb = xlrd.open_workbook(str(tmp))
            sheet_names = wb.sheet_names()
            def get_sheet(name):
                return wb.sheet_by_name(name)
            def cell_value(ws, row, col):
                value = ws.cell_value(row-1, col-1)
                if ws.cell_type(row-1, col-1) == xlrd.XL_CELL_DATE:
                    y, m, d, hh, mm, ss = xlrd.xldate_as_tuple(value, wb.datemode)
                    return date(y, m, d)
                return value
            max_row = lambda ws: ws.nrows
            max_col = lambda ws: ws.ncols
        else:
            from openpyxl import load_workbook
            wb=load_workbook(tmp,data_only=True,read_only=False)
            sheet_names = wb.sheetnames
            get_sheet = lambda name: wb[name]
            cell_value = lambda ws, row, col: ws.cell(row, col).value
            max_row = lambda ws: ws.max_row
            max_col = lambda ws: ws.max_column
        imported={'postos':0,'funcionarios':0,'marcacoes_escala':0,'feriados':0}; imported_periods={}
        with conn() as c:
            for sheet in ('BASSE','HUMMER'):
                if sheet not in sheet_names: continue
                ws=get_sheet(sheet)
                # O período vem do texto da célula A1 (ex.: "BASSE - ESCALA DE 06/11/2026 À 05/12/2026");
                # cada aba pode ter um período diferente e qualquer data é aceita.
                title=' '.join(str(cell_value(ws,1,col) or '') for col in range(1,min(max_col(ws),5)+1))
                found=parse_sheet_period(title)
                if not found:
                    title=' '.join(str(cell_value(ws,r_,1) or '') for r_ in range(2,min(max_row(ws),3)+1))
                    found=parse_sheet_period(title)
                if not found: raise HTTPException(400,f'Não foi possível identificar o período da aba {sheet}. A célula A1 deve conter as datas, por exemplo: {sheet} - ESCALA DE 06/11/2026 À 05/12/2026.')
                inicio,fim=found
                if fim < inicio: raise HTTPException(400,f'Período inválido na aba {sheet}: a data final é anterior à inicial.')
                imported_periods[sheet]={'inicio':inicio.isoformat(),'fim':fim.isoformat(),'periodo':period_key_of(inicio)}
                total=(fim-inicio).days+1; current_post=None; post_occurrences={}
                # Anotações em células mescladas (ex.: FÉRIAS 12/10 À 10/11) ficam só na primeira
                # célula do bloco; aqui o texto passa a valer para todos os dias cobertos pela mesclagem.
                merged_text={}
                if suffix != '.xls':
                    for rng in ws.merged_cells.ranges:
                        if rng.min_row == rng.max_row and rng.max_col > rng.min_col and rng.min_col >= 6:
                            top=ws.cell(rng.min_row, rng.min_col).value
                            if top is not None and str(top).strip()!='':
                                for col in range(rng.min_col+1, rng.max_col+1):
                                    merged_text[(rng.min_row,col)]=top
                for row_idx in range(1,max_row(ws)+1):
                    a=cell_value(ws,row_idx,1); b=cell_value(ws,row_idx,2)
                    if isinstance(a,str) and a.strip().upper().startswith('POSTO'):
                        post_name=a.strip(); occurrence=post_occurrences.get(post_name,0); post_occurrences[post_name]=occurrence+1
                        matches=c.execute('SELECT id FROM posts WHERE setor=? AND nome=? ORDER BY id',(sheet,post_name)).fetchall()
                        if occurrence < len(matches):
                            current_post=matches[occurrence]['id']; c.execute('UPDATE posts SET ativo=1,descricao=? WHERE id=?',(post_name,current_post))
                        else:
                            cur=c.execute('INSERT INTO posts(setor,nome,descricao) VALUES(?,?,?)',(sheet,post_name,post_name)); current_post=cur.lastrowid; imported['postos']+=1
                    elif current_post and isinstance(a,(int,float)) and b and str(b).strip():
                        re_value=str(int(a)) if isinstance(a,float) and a.is_integer() else str(a).strip(); name=str(b).strip()
                        found=c.execute('SELECT id FROM employees WHERE re=? AND post_id=?',(re_value,current_post)).fetchone()
                        vals=(name,str(cell_value(ws,row_idx,3) or '').strip(),str(cell_value(ws,row_idx,4) or '').strip(),str(cell_value(ws,row_idx,5) or '').strip())
                        if found:
                            employee_id=found['id']; c.execute('UPDATE employees SET nome=?,contato=?,horario=?,escala=?,ativo=1 WHERE id=?',(*vals,employee_id))
                        else:
                            cur=c.execute('INSERT INTO employees(re,nome,contato,horario,escala,post_id) VALUES(?,?,?,?,?,?)',(re_value,*vals,current_post)); employee_id=cur.lastrowid; imported['funcionarios']+=1
                        for offset in range(min(total,max_col(ws)-5)):
                            raw=cell_value(ws,row_idx,6+offset)
                            if raw is None or str(raw).strip()=='': raw=merged_text.get((row_idx,6+offset))
                            if raw is None or str(raw).strip()=='': continue
                            day=(inicio+timedelta(days=offset)).isoformat(); status=str(raw).strip()
                            if status.strip().upper() == 'F': status = 'F'
                            c.execute("""INSERT INTO schedule(employee_id,data,status,observacao) VALUES(?,?,?,?)
                                ON CONFLICT(employee_id,data) DO UPDATE SET status=excluded.status,observacao=excluded.observacao
                                WHERE schedule.observacao='Importado da planilha'""",(employee_id,day,status,'Importado da planilha'))
                            imported['marcacoes_escala']+=1
            if 'FERIADOS' in sheet_names:
                ws=get_sheet('FERIADOS')
                for row_idx in range(2,max_row(ws)+1):
                    row=[cell_value(ws,row_idx,col) for col in range(1,min(max_col(ws),3)+1)]
                    name=row[1] if len(row)>1 else None; dt=row[2] if len(row)>2 else None
                    if not name: continue
                    day=dt.date().isoformat() if isinstance(dt,datetime) else dt.isoformat() if isinstance(dt,date) else ''; title=str(name).strip()
                    if not c.execute('SELECT id FROM holidays WHERE nome=? AND data=?',(title,day)).fetchone():
                        c.execute('INSERT INTO holidays(nome,data) VALUES(?,?)',(title,day)); imported['feriados']+=1
        if suffix != '.xls': wb.close()
        return {'ok':True,'importados':imported,'periodos':imported_periods,'aviso':'Importação concluída. Marcações existentes, inclusive F de folga, são preservadas; feriados nacionais e datas móveis são gerados automaticamente no banco para cada ano consultado.'}
    except HTTPException: raise
    except Exception as e: raise HTTPException(400,f'Falha ao importar planilha: {e}')
    finally:
        try: tmp.unlink(missing_ok=True)
        except OSError: pass

@app.get('/api/backup')
def backup():
    if not DB.exists():
        raise HTTPException(404, 'Banco ainda não criado')
    # A API backup do SQLite cria uma cópia consistente mesmo com o banco em WAL
    # e enquanto outros aparelhos continuam consultando ou alterando a escala.
    backup_path = DATA / f"backup_escala_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    try:
        with conn() as source, sqlite3.connect(backup_path) as destination:
            source.backup(destination)
        return FileResponse(
            backup_path,
            filename=f'backup_escala_{date.today().isoformat()}.db',
            media_type='application/octet-stream',
            background=BackgroundTask(lambda: backup_path.unlink(missing_ok=True)),
        )
    except Exception as exc:
        backup_path.unlink(missing_ok=True)
        raise HTTPException(500, f'Não foi possível gerar o backup: {exc}')
