ESCALA PROFISSIONAL OFFLINE — SERVIDOR LOCAL

1. Copie a pasta server para o computador Windows que ficará ligado.
2. Instale Python 3.11 ou superior e marque “Add Python to PATH”.
3. Execute INICIAR_SERVIDOR.bat. Na primeira execução, ele cria o ambiente Python e instala as dependências (precisa de internet nessa primeira vez). O servidor será iniciado em segundo plano, o navegador abrirá depois que o painel responder e um ícone ficará na área de notificação perto do relógio.
4. Permita o acesso à rede privada no Firewall do Windows, se solicitado.
5. No PC, abra http://127.0.0.1:8765.
6. O painel mostra o endereço IP do PC para configurar os celulares. Todos devem estar na mesma rede Wi-Fi.
7. Para iniciar o servidor automaticamente ao entrar no Windows, execute INSTALAR_INICIALIZACAO_WINDOWS.bat uma vez. O servidor iniciará sem exibir a janela CMD; o navegador abrirá automaticamente após o painel ficar pronto. O ícone da bandeja permite abrir o painel novamente, encerrar o servidor ou fechar o gerenciador. Para remover a inicialização automática, execute REMOVER_INICIALIZACAO_WINDOWS.bat.

O banco fica em server/data/escala_profissional.db e é criado automaticamente.
Use o botão “Baixar backup” no painel para exportar uma cópia.
Importe a planilha .xlsm/.xlsx na aba “Importar planilha”. O sistema importa postos, funcionários, marcações preenchidas e feriados.

IMPORTANTE: sem login, qualquer aparelho que alcance o servidor na rede poderá alterar os dados. Use uma rede Wi-Fi privada e não exponha a porta 8765 à internet. O PC deve permanecer ligado com o servidor em execução.


Atualização v1.7: inclui registros de atestados, afastamentos e reciclagem. A reciclagem calcula automaticamente cinco dias corridos, contando o dia inicial. As ocorrências aparecem na escala mensal. A planilha-base enviada está em planilha_base/Escala_06-10-2026_a_05-11-2026.xlsx; o arquivo .xls original foi convertido para .xlsx para compatibilidade com o importador.


Os arquivos GERENCIADOR_BANDEJA.ps1 e INICIAR_COM_ICONE.vbs controlam o ícone da área de notificação e a abertura do navegador. Se houver falha, consulte inicializacao_servidor.log na pasta server. O banco em data/ não é apagado pelos scripts de inicialização.


Inicializacao oculta: o atalho do Windows chama INICIAR_SERVIDOR_OCULTO.vbs, que executa o INICIAR_SERVIDOR.bat sem janela CMD. A saida fica registrada em inicializacao_launcher.log para diagnostico.


CORRECAO DE INICIALIZACAO: o atalho da pasta Inicializar chama diretamente o gerenciador PowerShell oculto (INICIAR_COM_ICONE.vbs), em vez de encadear o BAT. Isso evita a corrida entre o BAT terminar e o gerenciador/browser iniciar. Se o atalho antigo existir, execute INSTALAR_INICIALIZACAO_WINDOWS.bat novamente para substitui-lo.
