!macro customInit
  nsExec::ExecToLog 'taskkill /F /IM "AutoCut Studio.exe" /T'
  nsExec::ExecToLog 'taskkill /F /IM "autocut-backend.exe" /T'
!macroend

!macro customUnInit
  nsExec::ExecToLog 'taskkill /F /IM "AutoCut Studio.exe" /T'
  nsExec::ExecToLog 'taskkill /F /IM "autocut-backend.exe" /T'
!macroend
