!macro customInit
  nsExec::ExecToLog 'taskkill /F /IM "VideoLab Pro.exe" /T'
  nsExec::ExecToLog 'taskkill /F /IM "videolab-backend.exe" /T'
  Sleep 1500
!macroend

!macro customUnInstall
  nsExec::ExecToLog 'taskkill /F /IM "VideoLab Pro.exe" /T'
  nsExec::ExecToLog 'taskkill /F /IM "videolab-backend.exe" /T'
  Sleep 1500
!macroend
