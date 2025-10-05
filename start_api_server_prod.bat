@echo off
chcp 65001 >nul
REM CAN SLIM 后端API服务器启动脚本（生产环境）
REM 自动检测并创建虚拟环境、安装依赖

echo.
echo ======================================================================
echo [CAN SLIM 后端API服务器启动 - 生产环境]
echo ======================================================================
echo.

REM 步骤1：检查虚拟环境是否存在
if not exist "venv\Scripts\python.exe" (
    echo [步骤1] 虚拟环境不存在，正在创建...
    python -m venv venv
    if errorlevel 1 (
        echo [错误] 虚拟环境创建失败
        echo [提示] 请检查：
        echo    1. Python 是否已安装：python --version
        echo    2. Python 是否在系统 PATH 中
        echo    3. 是否有写入权限
        pause
        exit /b 1
    )
    echo [成功] 虚拟环境创建成功
    echo.
) else (
    echo [步骤1] 虚拟环境已存在
)

REM 步骤2：激活虚拟环境
echo [步骤2] 激活虚拟环境...
call venv\Scripts\activate

REM 步骤3：检查生产环境依赖
echo.
echo [步骤3] 检查生产环境依赖...
python -c "import waitress" 2>nul
if errorlevel 1 (
    echo [提示] Waitress WSGI 服务器未安装
    echo [安装] 正在安装生产环境依赖（29个核心库）...
    echo.
    pip install -r requirements-prod.txt
    if errorlevel 1 (
        echo [错误] 依赖安装失败
        echo [提示] 请检查：
        echo    1. 网络连接是否正常
        echo    2. requirements-prod.txt 文件是否存在
        echo    3. 尝试手动安装：pip install -r requirements-prod.txt
        pause
        exit /b 1
    )
    echo.
    echo [成功] 依赖安装完成
) else (
    echo [成功] 生产环境依赖已安装
)

REM 步骤4：检查数据库配置
echo.
echo [步骤4] 检查数据库配置...
if not exist "api\database\database_config_multi.ini" (
    echo [错误] 数据库配置文件不存在：api\database\database_config_multi.ini
    echo [提示] 请先配置数据库连接信息
    pause
    exit /b 1
)
echo [成功] 数据库配置文件存在

echo.
echo [启动] 使用 Waitress WSGI 服务器（生产级）
echo.
echo ======================================================================
echo 支持的接口：
echo    - POST /api/eps_analysis       # EPS基本面分析
echo    - POST /api/growth_analysis     # 成长性分析
echo    - POST /api/roe_analysis        # ROE分析
echo    - POST /api/rps_analysis        # RPS强度分析
echo    - GET  /api/rps_rankings        # RPS排名
echo    - POST /api/search_stocks       # 股票搜索
echo    - GET  /api/health              # 健康检查
echo.
echo 访问地址：http://localhost:5000
echo 日志文件：api_server.log
echo 停止服务：按 Ctrl+C
echo ======================================================================
echo.

REM 启动API服务器（生产模式，默认不带参数）
python api_server.py

REM 如果脚本结束，暂停以查看错误信息
pause
