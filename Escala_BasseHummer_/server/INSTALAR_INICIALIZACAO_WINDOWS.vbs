Option Explicit
Dim shell, fso, startup, target, linkPath, shortcut, wscriptPath
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
startup = shell.SpecialFolders("Startup")
target = fso.BuildPath(fso.GetParentFolderName(WScript.ScriptFullName), "INICIAR_COM_ICONE.vbs")
If Not fso.FileExists(target) Then
  MsgBox "Arquivo de inicializacao nao encontrado: " & target, vbCritical, "Escala BasseHummer"
  WScript.Quit 2
End If
linkPath = fso.BuildPath(startup, "Escala BasseHummer Servidor.lnk")
wscriptPath = shell.ExpandEnvironmentStrings("%SystemRoot%\System32\wscript.exe")
Set shortcut = shell.CreateShortcut(linkPath)
shortcut.TargetPath = wscriptPath
shortcut.Arguments = Chr(34) & target & Chr(34)
shortcut.WorkingDirectory = fso.GetParentFolderName(target)
shortcut.WindowStyle = 7
shortcut.Description = "Inicia o gerenciador Escala BasseHummer e abre o painel"
shortcut.Save
WScript.Echo "Atalho criado em: " & linkPath
