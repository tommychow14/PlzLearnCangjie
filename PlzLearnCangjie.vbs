' PlzLearnCangjie launcher with no Cmd window at all.
' Double-click this file. First run (no .venv yet) opens run.bat visibly
' so install progress/errors are seen; after that it starts pythonw hidden.
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("Wscript.Shell")
folder = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = folder & "\.venv\Scripts\pythonw.exe"
If fso.FileExists(pythonw) Then
    shell.CurrentDirectory = folder
    shell.Run """" & pythonw & """ """ & folder & "\bootstrap.py""", 0, False
Else
    shell.Run """" & folder & "\run.bat""", 1, False
End If
