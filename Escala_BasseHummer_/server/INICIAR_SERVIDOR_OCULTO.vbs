Option Explicit
Dim shell, fso, base, launcher, logFile, command, powershell, ps1
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
launcher = fso.BuildPath(base, "GERENCIADOR_BANDEJA.ps1")
logFile = fso.BuildPath(base, "inicializacao_launcher.log")
powershell = shell.ExpandEnvironmentStrings("%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe")
If Not fso.FileExists(launcher) Then
  MsgBox "GERENCIADOR_BANDEJA.ps1 nao encontrado em:" & vbCrLf & base, vbCritical, "Escala BasseHummer"
  WScript.Quit 2
End If
If Not fso.FileExists(powershell) Then powershell = "powershell.exe"
shell.CurrentDirectory = base
command = """" & powershell & """ -NoLogo -NoProfile -ExecutionPolicy Bypass -STA -File """" & launcher & """" >> """" & logFile & """" 2>&1"
shell.Run command, 0, False
