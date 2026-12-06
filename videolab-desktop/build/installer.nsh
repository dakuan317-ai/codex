!macro customInit
  nsExec::ExecToLog 'taskkill /F /IM "VideoLab Pro.exe" /T'
  nsExec::ExecToLog 'taskkill /F /IM "videolab-backend.exe" /T'
!macroend

!macro customUnInit
  nsExec::ExecToLog 'taskkill /F /IM "VideoLab Pro.exe" /T'
  nsExec::ExecToLog 'taskkill /F /IM "videolab-backend.exe" /T'
!macroend
