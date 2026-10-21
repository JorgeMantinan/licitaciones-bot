' ==========================================================================
'  Bot de licitaciones de software - lanzador silencioso (Windows)
'  Ejecuta ejecutar_bot.bat con la ventana CMD oculta (argumento 0 de Run)
'  para poder programar la tarea diaria en el Programador de Tareas.
' ==========================================================================

Option Explicit

Dim shell, fso, carpeta, bat
Dim rutaError

On Error Resume Next

Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

' Carpeta donde vive este fichero .vbs
carpeta = fso.GetParentFolderName(WScript.ScriptFullName)
bat = fso.BuildPath(carpeta, "ejecutar_bot.bat")

If Not fso.FileExists(bat) Then
    MsgBox "No se encuentra ejecutar_bot.bat en:" & vbCrLf & carpeta, _
           vbCritical, "Bot de licitaciones"
    WScript.Quit 1
End If

' Directorio de trabajo = carpeta del proyecto (los resultados se guardan aqui)
shell.CurrentDirectory = carpeta

' Avisa al .bat de que debe salir sin pausar la ventana oculta
shell.Environment("Process")("BOT_SILENCIOSO") = "1"

' Reenvia al .bat los argumentos recibidos, p. ej.:
'   wscript.exe ejecutar_silencioso.vbs --incluir-menores
Dim extra, arg
extra = ""
For Each arg In WScript.Arguments
    extra = extra & " " & """" & arg & """"
Next

' Run(ruta, 0, False) -> 0 = ventana oculta, False = no esperar a que termine
shell.Run """" & bat & """" & extra, 0, False

If Err.Number <> 0 Then
    rutaError = "Error al lanzar el bot (" & Err.Number & "): " & Err.Description
    MsgBox rutaError, vbExclamation, "Bot de licitaciones"
    Err.Clear
End If

Set fso = Nothing
Set shell = Nothing
