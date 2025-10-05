@echo off
chcp 65001 >nul
REM CAN SLIM 后端一键部署脚本（从零到运行）
REM 自动完成：创建虚拟环境 -> 安装依赖 -> 配置检查 -> 启动服务

echo.
echo ======================================================================
echo [CAN SLIM 后端一键部署脚本]
echo ======================================================================
echo 此脚本将自动完成以下步骤：
echo   1. 检查/创建虚拟环境
echo   2. 安装生产环境依赖
echo   3. 检查数据库配置
echo   4. 测试数据库连接
echo   5. 启动生产服务器
echo ======================================================================
echo.

REM ========== 步骤1：检查 Python ==========
echo [1/5] 检查 Python 环境...
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] Python 未安装或不在 PATH 中
    echo [提示] 请先安装 Python 3.8+ 并添加到系统 PATH
    echo [下载] https://www.python.org/downloads/
    pause
    exit /b 1
)
echo [成功] Python 已安装
python --version
echo.

REM ========== 步骤2：创建虚拟环境 ==========
echo [2/5] 检查虚拟环境...
if not exist "venv\Scripts\python.exe" (
    echo [创建] 虚拟环境不存在，正在创建...
    python -m venv venv
    if errorlevel 1 (
        echo [错误] 虚拟环境创建失败
        pause
        exit /b 1
    )
    echo [成功] 虚拟环境创建成功
) else (
    echo [成功] 虚拟环境已存在
)
echo.

REM ========== 步骤3：激活虚拟环境并安装依赖 ==========
echo [3/5] 安装生产环境依赖...
call venv\Scripts\activate

REM 检查是否需要安装依赖
python -c "import waitress" 2>nul
if errorlevel 1 (
    echo [安装] 正在安装 29 个核心库...
    echo [提示] 这可能需要几分钟，请耐心等待...
    echo.
    pip install -r requirements-prod.txt
    if errorlevel 1 (
        echo [错误] 依赖安装失败
        echo [提示] 可能的原因：
        echo    1. 网络连接问题
        echo    2. pip 版本过低（尝试：python -m pip install --upgrade pip）
        echo    3. requirements-prod.txt 文件损坏
        pause
        exit /b 1
    )
    echo.
    echo [成功] 依赖安装完成
) else (
    echo [成功] 依赖已安装，跳过安装步骤
)
echo.

REM ========== 步骤4：检查数据库配置 ==========
echo [4/5] 检查数据库配置...
if not exist "api\database\database_config_multi.ini" (
    echo [错误] 数据库配置文件不存在
    echo [提示] 请创建文件：api\database\database_config_multi.ini
    pause
    exit /b 1
)

REM 提取当前激活的数据库环境
echo [成功] 数据库配置文件存在
echo [测试] 正在测试数据库连接...
echo.
python api\database\database_config_manager.py test
if errorlevel 1 (
    echo.
    echo [警告] 数据库连接测试失败
    echo [提示] 请检查 api\database\database_config_multi.ini 中的配置
    echo [注意] 特别检查：
    echo    - host（数据库地址）
    echo    - port（端口，默认 3306）
    echo    - user（用户名）
    echo    - password（密码）
    echo    - database（数据库名）
    echo.
    set /p continue="是否继续启动服务器？(y/n): "
    if /i not "%continue%"=="y" (
        pause
        exit /b 1
    )
) else (
    echo [成功] 数据库连接成功
)
echo.

REM ========== 步骤5：启动服务器 ==========
echo [5/5] 启动生产服务器...
echo.
echo ======================================================================
echo 支持的接口：
echo    - GET  /api/health              # 健康检查
echo    - POST /api/search_stocks       # 股票搜索
echo    - GET  /api/all_stocks          # 获取所有股票
echo    - POST /api/eps_analysis        # EPS基本面分析
echo    - POST /api/growth_analysis     # 成长性分析
echo    - POST /api/roe_analysis        # ROE分析
echo    - POST /api/rps_analysis        # RPS强度分析
echo    - GET  /api/rps_rankings        # RPS排名
echo.
echo 访问地址：http://localhost:5000
echo 日志文件：api_server.log
echo 停止服务：按 Ctrl+C
echo ======================================================================
echo.

REM 启动API服务器（生产模式）
python api_server.py

REM 如果服务器异常退出，暂停以查看错误
echo.
echo [停止] 服务器已停止
pause
