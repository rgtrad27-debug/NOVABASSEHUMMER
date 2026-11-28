$ErrorActionPreference = 'Stop'
$base = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $base '.venv\Scripts\python.exe'
$url = 'http://127.0.0.1:8765/'
$serverProcess = $null
$serverStartedHere = $false
$log = Join-Path $base 'inicializacao_servidor.log'

function Write-Log([string]$message) {
    try { Add-Content -LiteralPath $log -Value ("[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $message) -Encoding UTF8 } catch {}
}
function Test-Panel {
    try {
        $request = [System.Net.HttpWebRequest]::Create($url)
        $request.Method = 'GET'
        $request.Timeout = 1500
        $request.ReadWriteTimeout = 1500
        $request.Proxy = $null
        $response = $request.GetResponse()
        $code = [int]$response.StatusCode
        $response.Close()
        return ($code -ge 200 -and $code -lt 500)
    } catch { return $false }
}

try {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing

    Write-Log ('Gerenciador iniciado. Pasta=' + $base)
    if (-not (Test-Path -LiteralPath $python)) {
        throw "Python do ambiente virtual nao encontrado: $python. Execute INICIAR_SERVIDOR.bat uma vez para preparar o servidor."
    }
    & $python -c 'import fastapi,uvicorn' 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'As dependencias do servidor nao estao instaladas. Execute INICIAR_SERVIDOR.bat.' }

    if (Test-Panel) {
        Write-Log 'O servidor ja estava ativo; nao foi iniciado outro processo.'
    } else {
        $serverArgs = '-m uvicorn app:app --host 0.0.0.0 --port 8765'
        $stdout = Join-Path $base 'servidor_stdout.log'
        $stderr = Join-Path $base 'servidor_erro.log'
        $serverProcess = Start-Process -FilePath $python -ArgumentList $serverArgs -WorkingDirectory $base -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
        $serverStartedHere = $true
        Write-Log ("Processo do servidor iniciado. PID={0}" -f $serverProcess.Id)
        $ready = $false
        for ($i = 0; $i -lt 120; $i++) {
            Start-Sleep -Seconds 1
            $serverProcess.Refresh()
            if ($serverProcess.HasExited) {
                throw "O processo do servidor encerrou antes de ficar pronto. Codigo: $($serverProcess.ExitCode). Consulte servidor_erro.log."
            }
            if (Test-Panel) { $ready = $true; break }
        }
        if (-not $ready) { throw 'O servidor nao respondeu em http://127.0.0.1:8765 dentro de 120 segundos. Consulte servidor_erro.log.' }
    }

    Start-Process -FilePath 'explorer.exe' -ArgumentList $url
    Write-Log 'Painel confirmado; solicitada abertura do navegador padrao.'

    $form = New-Object System.Windows.Forms.Form
    $form.Text = 'Escala BasseHummer'
    $form.ShowInTaskbar = $false
    $form.WindowState = [System.Windows.Forms.FormWindowState]::Minimized
    $form.Opacity = 0
    $form.Width = 1
    $form.Height = 1

    $menu = New-Object System.Windows.Forms.ContextMenuStrip
    $openItem = New-Object System.Windows.Forms.ToolStripMenuItem('Abrir painel')
    $stopItem = New-Object System.Windows.Forms.ToolStripMenuItem('Encerrar servidor')
    $exitItem = New-Object System.Windows.Forms.ToolStripMenuItem('Fechar gerenciador')
    [void]$menu.Items.Add($openItem)
    [void]$menu.Items.Add($stopItem)
    [void]$menu.Items.Add((New-Object System.Windows.Forms.ToolStripSeparator))
    [void]$menu.Items.Add($exitItem)

    $notify = New-Object System.Windows.Forms.NotifyIcon
    $iconFile = Join-Path $base 'bassehummer.ico'
    if (Test-Path -LiteralPath $iconFile) { $notify.Icon = New-Object System.Drawing.Icon($iconFile) }
    else { $notify.Icon = [System.Drawing.SystemIcons]::Application }
    $notify.Text = 'Escala BasseHummer - Servidor local'
    $notify.ContextMenuStrip = $menu
    $notify.Visible = $true

    $openAction = {
        if (Test-Panel) { Start-Process -FilePath 'explorer.exe' -ArgumentList $url }
        else { [System.Windows.Forms.MessageBox]::Show('O servidor nao esta respondendo. Execute INICIAR_SERVIDOR.bat.', 'Escala BasseHummer') | Out-Null }
    }
    $openItem.Add_Click($openAction)
    $notify.Add_DoubleClick($openAction)

    $stopItem.Add_Click({
        if ($script:serverStartedHere -and $null -ne $script:serverProcess) {
            $script:serverProcess.Refresh()
            if (-not $script:serverProcess.HasExited) { Stop-Process -Id $script:serverProcess.Id -Force }
            Write-Log 'Servidor encerrado pelo menu da bandeja.'
            $notify.ShowBalloonTip(2500, 'Escala BasseHummer', 'Servidor encerrado.', [System.Windows.Forms.ToolTipIcon]::Info)
        } else {
            [System.Windows.Forms.MessageBox]::Show('O servidor ja estava ativo antes deste gerenciador. Feche-o pelo processo que o iniciou.', 'Escala BasseHummer') | Out-Null
        }
    })
    $exitItem.Add_Click({
        if ($script:serverStartedHere -and $null -ne $script:serverProcess) {
            $script:serverProcess.Refresh()
            if (-not $script:serverProcess.HasExited) {
                $answer = [System.Windows.Forms.MessageBox]::Show('Deseja encerrar tambem o servidor?', 'Escala BasseHummer', [System.Windows.Forms.MessageBoxButtons]::YesNoCancel, [System.Windows.Forms.MessageBoxIcon]::Question)
                if ($answer -eq [System.Windows.Forms.DialogResult]::Cancel) { return }
                if ($answer -eq [System.Windows.Forms.DialogResult]::Yes) { Stop-Process -Id $script:serverProcess.Id -Force }
            }
        }
        $notify.Visible = $false
        $notify.Dispose()
        $form.Close()
    })
    $form.Add_Shown({ $form.Hide() })
    $form.Add_FormClosing({ if ($null -ne $notify) { $notify.Visible = $false; $notify.Dispose() } })
    $notify.ShowBalloonTip(3000, 'Escala BasseHummer', 'Servidor ativo. O painel foi aberto no navegador.', [System.Windows.Forms.ToolTipIcon]::Info)
    [System.Windows.Forms.Application]::Run($form)
}
catch {
    Write-Log ("ERRO: " + $_.Exception.Message)
    try {
        Add-Type -AssemblyName System.Windows.Forms -ErrorAction SilentlyContinue
        [System.Windows.Forms.MessageBox]::Show(("Nao foi possivel iniciar o Escala BasseHummer.`r`n`r`n{0}`r`n`r`nConsulte inicializacao_servidor.log e servidor_erro.log na pasta server." -f $_.Exception.Message), 'Escala BasseHummer - Erro', [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Error) | Out-Null
    } catch {}
    exit 1
}
