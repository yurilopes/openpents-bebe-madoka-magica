@echo off
setlocal

set "ROOT=%~dp0"
set "PET_ID=bebe-madoka-magica"
set "DISPLAY_NAME=Bebe (Madoka Magica)"

pushd "%ROOT%" || exit /b 1

python scripts\build_pet.py --source "%ROOT%." --output "%ROOT%dist" --pet-id "%PET_ID%" --display-name "%DISPLAY_NAME%" --force
if errorlevel 1 (
  echo Build failed.
  popd
  exit /b 1
)

python scripts\install_pet.py --dist "%ROOT%dist" --pet-id "%PET_ID%"
if errorlevel 1 (
  echo Install failed.
  popd
  exit /b 1
)

echo.
echo Updated %PET_ID% for Codex and OpenPets local folders.
echo If OpenPets is already running, restart it or reopen Manage Pets to refresh the local pet list.

popd
endlocal
