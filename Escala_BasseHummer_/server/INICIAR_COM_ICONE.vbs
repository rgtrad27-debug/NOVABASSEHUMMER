Option Explicit
Dim shell, fso, base, ps1, powershell, command
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
ps1 = fso.BuildPath(base, "GERENCIADOR_BANDEJA.ps1")
powershell = shell.ExpandEnvironmentStrings("%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe")
If Not fso.FileExists(ps1) Then
  MsgBox "Arquivo GERENCIADOR_BANDEJA.ps1 nao encontrado em:" & vbCrLf & base, vbCritical, "Escala BasseHummer"
  WScript.Quit 2
End If
If Not fso.FileExists(powershell) Then powershell = "powershell.exe"
command = """" & powershell & """ -NoLogo -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -STA -File """ & ps1 & """"
shell.Run command, 0, False
