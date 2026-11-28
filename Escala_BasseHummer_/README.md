# ESCALA BASSEHUMMER — servidor local (v1.9.1)

Projeto independente do aplicativo Firebase anterior. Um computador Windows mantém o banco SQLite central; os celulares Android conectados à mesma rede Wi-Fi acessam e atualizam os mesmos dados pelo aplicativo.

## O que está incluído

- `server/`: API local FastAPI, banco SQLite e painel responsivo.
- `android/`: aplicativo Android WebView, com botões visíveis para configurar o PC e atualizar a tela; valida e normaliza o endereço informado, aceitando IP com ou sem porta.
- `.github/workflows/android-apk.yml`: workflow para configurar Java 17, Android SDK 35, validar os arquivos e compilar APK debug no GitHub Actions.
- Cadastro/edição de postos e funcionários, férias, feriados, atestados, afastamentos e reciclagem.
- Grade mensal de escalas, filtragem por posto e edição de cada dia.
- Edição manual de uma marcação existente; reimportar a planilha não apaga essas alterações.
- Importação da planilha-base: abas BASSE e HUMMER, postos, funcionários e marcações da escala. O período é identificado pelas datas escritas no título de cada aba, inclusive na passagem de um mês para o seguinte.
- Backup consistente do banco SQLite, inclusive com o modo WAL ativo.
- Edição de períodos de férias já cadastrados.
- SQLite em modo WAL e espera de bloqueio para acessos concorrentes.
- Atualização periódica da grade sem perder a posição de rolagem.
- Aplicativo identificado como Escala BasseHummer; grade mensal com rolagem horizontal reforçada no Android e campos diários mais largos.
- Opção para iniciar o servidor automaticamente ao entrar no Windows.

## Instalar o servidor no PC Windows

1. Copie a pasta `server` para o computador que ficará ligado.
2. Instale Python 3.11 ou superior (marque **Add Python to PATH**).
3. Execute `INICIAR_SERVIDOR.bat`. Na primeira vez, o script cria o ambiente e instala as dependências; essa etapa precisa de internet. O servidor roda em segundo plano, abre o navegador somente após o painel responder e mostra um ícone na área de notificação.
4. Permita o acesso na rede privada do Windows Firewall, se solicitado.
5. Abra o painel no PC em `http://127.0.0.1:8765`.
6. O endereço de rede para os celulares aparece no cabeçalho do painel. Os aparelhos devem estar na mesma rede Wi-Fi.
7. Para iniciar o servidor automaticamente quando o usuário entrar no Windows, execute `INSTALAR_INICIALIZACAO_WINDOWS.bat` uma vez. O navegador abre após o painel ficar pronto; o ícone perto do relógio permite abrir o painel e encerrar o servidor. Para desfazer, use `REMOVER_INICIALIZACAO_WINDOWS.bat`.

O banco fica em `server/data/escala_profissional.db`. O botão **Baixar backup** exporta uma cópia do banco.

## Instalar o aplicativo Android

- O projeto está configurado para Android 13 ou superior (`minSdk 33`).
- Compile `android/app` no Android Studio ou use o workflow do GitHub Actions.
- Instale o APK no celular, conecte-o ao mesmo Wi-Fi do PC e informe o endereço do servidor mostrado no painel (ex.: `http://192.168.0.100:8765`).
- O PC precisa permanecer ligado e com o servidor em execução. Os dados são compartilhados entre todos os aparelhos que acessarem esse servidor.

## Importar a planilha

Na aba **Importar planilha**, selecione o arquivo convertido para `.xlsx` em `planilha_base/Escala_06-10-2026_a_05-11-2026.xlsx` (a planilha recebida originalmente estava em `.xls`). A importação preserva os blocos de postos, funcionários e códigos de escala preenchidos nos dias. O arquivo recebido contém apenas as abas BASSE e HUMMER; não contém uma aba FERIADOS, portanto os feriados continuam no cadastro próprio do aplicativo. Reimportar atualiza cadastros identificados por RE e posto e as marcações importadas, sem duplicar cadastros e sem sobrescrever marcações manuais.

## Atestados, afastamentos e reciclagem

A aba **Atestados / Afastamentos / Reciclagem** permite registrar o funcionário, tipo, início, fim e observações. Para reciclagem, o fim é calculado automaticamente como o quinto dia corrido contando a data inicial (início + 4 dias). As ocorrências aparecem identificadas na grade mensal, sem apagar marcações manuais já existentes. O banco existente recebe a nova tabela automaticamente ao iniciar o servidor; os dados atuais não são apagados.

A planilha com dados pessoais não está incluída no ZIP do projeto; selecione-a diretamente no PC.

## Limites e segurança

- Não usa Firebase, nuvem ou contas de usuário. Conforme solicitado, não há tela de login; qualquer dispositivo que alcance o servidor na rede poderá alterar os dados.
- Use uma rede Wi-Fi privada e confiável; não exponha a porta 8765 à internet nem configure redirecionamento de porta no roteador.
- Se o PC desligar, os celulares não terão acesso ao banco até o servidor voltar.
- A sincronização é pela leitura do banco central; o painel dos outros aparelhos atualiza a grade aberta periodicamente.
- O APK desta pasta é o projeto-fonte. O arquivo APK precisa ser compilado pelo Android Studio ou pelo workflow.


## Validação técnica
Consulte `VALIDACAO_TECNICA.txt` e `android/COMO_GERAR_APK.txt`. O APK ainda precisa ser compilado pelo workflow do GitHub Actions ou pelo Android Studio; não há APK compilado dentro deste ZIP.


## Atualização 2.0.3 — Wi-Fi exclusivo e interface Android offline

- O Android solicita qualquer rede Wi-Fi disponível (com ou sem internet) e vincula o tráfego do aplicativo a essa rede. Os dados móveis podem permanecer ligados, mas não são usados pelo app. A busca não exclui redes Wi-Fi que tenham internet.
- A interface do aplicativo é carregada dos arquivos incluídos no APK, portanto abre mesmo sem conexão com o computador.
- Quando o servidor estiver acessível na mesma rede Wi-Fi, o app consulta e sincroniza os dados com o banco central do PC.
- O cache e a fila offline do aplicativo preservam consultas e alterações feitas sem conexão até a próxima sincronização.
- É necessário gerar e instalar um novo APK usando o projeto Android atualizado. O APK antigo não contém esta correção.
- Na primeira utilização, conecte uma vez ao servidor para preencher o cache local; sem esse primeiro carregamento ainda não haverá registros locais para consultar.
