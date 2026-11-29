@echo off
rem Captura en GitHub los secretos y variables del despliegue.
rem Lo ejecuta la persona duena de la llave:
rem
rem     scripts\configurar_secretos.cmd "C:\ruta\llave.pem" IP
rem
rem Ningun valor secreto se muestra en pantalla ni se guarda en archivos.
setlocal
set "LLAVE=%~1"
set "IP=%~2"
set "REPO=MarkG777/parcial2-cicd-observabilidad"
if "%IP%"=="" goto uso
if not exist "%LLAVE%" goto uso
set "DOMINIO=%IP:.=-%.sslip.io"
set "SSH_EC2=ssh -i "%LLAVE%" -o BatchMode=yes -o ConnectTimeout=15 ubuntu@%IP%"

echo [1/4] Comprobando la conexion con el servidor y la sesion de GitHub...
%SSH_EC2% "grep -q ZO_ROOT_USER_PASSWORD= parcial2/.env" || goto error
gh auth status >nul 2>&1 || goto error

echo [2/4] Secretos del servidor...
gh secret set EC2_HOST --repo %REPO% --body "%IP%" || goto error
gh secret set EC2_SSH_KEY --repo %REPO% < "%LLAVE%" || goto error

echo [3/4] Secretos de OpenObserve (viajan directo del servidor a GitHub)...
gh secret set OPENOBSERVE_URL --repo %REPO% --body "https://%DOMINIO%/o2" || goto error
%SSH_EC2% "grep ZO_ROOT_USER_EMAIL= parcial2/.env | cut -d= -f2- | tr -d '\n'" | gh secret set OPENOBSERVE_USER --repo %REPO% || goto error
%SSH_EC2% "grep ZO_ROOT_USER_PASSWORD= parcial2/.env | cut -d= -f2- | tr -d '\n'" | gh secret set OPENOBSERVE_PASSWORD --repo %REPO% || goto error

echo [4/4] Variables y activacion del despliegue...
gh variable set URL_PUBLICA --repo %REPO% --body "https://%DOMINIO%" || goto error
gh variable set DESPLIEGUE_ACTIVO --repo %REPO% --body "true" || goto error

echo.
echo Listo. Secretos y variables registrados en %REPO%:
gh secret list --repo %REPO%
gh variable list --repo %REPO%
exit /b 0

:uso
echo Uso: scripts\configurar_secretos.cmd "C:\ruta\llave.pem" IP
exit /b 1

:error
echo.
echo ERROR: el paso anterior fallo. No continues; revisa el mensaje.
exit /b 1
