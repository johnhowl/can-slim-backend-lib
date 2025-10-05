# CAN SLIM 后端生产环境部署指南

## 📋 概述

本文档详细说明如何将 CAN SLIM 后端 API 服务器部署到生产环境，确保稳定、高性能运行。

---

## 🔄 与开发环境的主要区别

| 项目 | 开发环境 | 生产环境 |
|------|---------|---------|
| **WSGI 服务器** | Flask 内置（不稳定） | Waitress（生产级） |
| **调试模式** | DEBUG=True | DEBUG=False |
| **依赖库** | requirements.txt (120+) | requirements-prod.txt (29个核心库) |
| **线程数** | 默认单线程 | 8-32线程（可配置） |
| **日志级别** | DEBUG | INFO/WARNING |
| **启动脚本** | start_api_server.bat | start_api_server_prod.bat |
| **启动参数** | python api_server.py --dev | python api_server.py |

---

## ✅ 生产环境部署检查清单

### 1. 环境准备
- [ ] Python 3.8+ 已安装
- [ ] MySQL 8.0+ 数据库已配置
- [ ] 数据库表结构已创建
- [ ] 网络端口 5000 已开放（或使用其他端口）
- [ ] 虚拟环境已创建

### 2. 依赖安装
- [ ] 已安装 requirements-prod.txt（包含 Waitress）
- [ ] 已验证所有依赖正确安装

### 3. 配置文件
- [ ] 数据库配置：`api/database/database_config_multi.ini` 已配置生产环境
- [ ] 环境变量：`.env` 文件已创建并配置（可选）
- [ ] 日志配置：已确认日志文件路径可写

### 4. 安全检查
- [ ] DEBUG 模式已关闭
- [ ] 数据库密码已更新（非默认密码）
- [ ] CORS 配置已限制允许的域名
- [ ] 敏感信息已从代码中移除

### 5. 性能优化
- [ ] Waitress 线程数已根据 CPU 核心数调整
- [ ] 数据库连接池大小已配置
- [ ] 日志级别已设置为 INFO 或 WARNING

---

## 🚀 快速部署（Windows）

### 第一次部署

```bash
# 1. 进入项目目录
cd E:\project\can-slim-backend-lib

# 2. 创建虚拟环境
python -m venv venv

# 3. 激活虚拟环境
venv\Scripts\activate

# 4. 安装生产环境依赖
pip install -r requirements-prod.txt

# 5. 配置数据库
# 编辑 api/database/database_config_multi.ini
# 将 [active] 段的 environment 改为生产环境（如 aliyun）

# 6. （可选）配置环境变量
copy .env.example .env
# 编辑 .env 文件，设置 APP_ENV=production

# 7. 启动生产服务器
start_api_server_prod.bat
```

### 日常启动

```bash
# 直接双击或运行
start_api_server_prod.bat
```

---

## 🔧 配置优化

### 1. Waitress 性能调优

根据您的硬件配置（AMD R9 9950X3D，16核心）：

**编辑 .env 文件：**
```bash
# WSGI 服务器配置
WAITRESS_THREADS=32  # 16核心 × 2 = 32线程（I/O密集型）
CHANNEL_TIMEOUT=60   # 请求超时60秒
CLEANUP_INTERVAL=30  # 清理间隔30秒
```

**或直接修改 api_server.py 中的配置：**
```python
serve(
    app,
    host='0.0.0.0',
    port=5000,
    threads=32,  # 修改为32
    channel_timeout=60,
    cleanup_interval=30,
    url_scheme='http'
)
```

### 2. 数据库连接池优化

**编辑 .env 文件：**
```bash
DB_POOL_SIZE=10  # 根据并发请求数调整（建议5-20）
```

### 3. 日志配置

**编辑 .env 文件：**
```bash
LOG_LEVEL=INFO  # 或 WARNING（生产环境建议）
LOG_FILE=api_server.log
```

---

## 📊 性能基准测试

### 测试环境
- **CPU**: AMD R9 9950X3D（16核心）
- **内存**: 96GB
- **显卡**: RTX 5080 16GB
- **数据库**: MySQL 8.0

### 预期性能指标

| 指标 | 目标值 |
|------|--------|
| 并发请求 | 100+ QPS |
| 响应时间（健康检查） | < 10ms |
| 响应时间（股票搜索） | < 50ms |
| 响应时间（EPS分析） | < 200ms |
| 响应时间（RPS分析） | < 300ms |
| 内存占用 | < 500MB |

### 性能测试命令

**使用 Apache Bench (ab):**
```bash
# 安装 Apache Bench
# Windows: 下载 Apache HTTP Server
# Linux: sudo apt-get install apache2-utils

# 测试健康检查接口（100并发，1000请求）
ab -n 1000 -c 100 http://localhost:5000/api/health

# 测试股票搜索接口
ab -n 1000 -c 50 -p search.json -T application/json http://localhost:5000/api/search_stocks
```

**search.json 示例：**
```json
{"keyword": "平安", "limit": 10}
```

---

## 🔒 安全最佳实践

### 1. 数据库安全
- ✅ 使用强密码
- ✅ 限制数据库访问IP
- ✅ 定期备份数据库
- ✅ 使用独立的数据库用户（最小权限原则）

### 2. 应用安全
- ✅ 关闭 DEBUG 模式
- ✅ 配置 CORS 白名单（不使用 `*`）
- ✅ 定期更新依赖库
- ✅ 使用 HTTPS（通过 Nginx 反向代理）

### 3. 服务器安全
- ✅ 配置防火墙（仅开放必要端口）
- ✅ 使用非 root 用户运行服务
- ✅ 定期更新系统补丁
- ✅ 配置日志监控和告警

---

## 📈 监控和维护

### 1. 日志监控

**实时查看日志：**
```bash
# Windows
type api_server.log

# 持续监控（需要额外工具）
Get-Content api_server.log -Wait  # PowerShell
```

**日志分析关键字：**
- `ERROR` - 错误信息
- `WARNING` - 警告信息
- `数据库连接失败` - 数据库问题
- `500` - 服务器内部错误

### 2. 健康检查

**定时检查服务状态：**
```bash
# Windows 任务计划程序 + PowerShell
Invoke-RestMethod -Uri "http://localhost:5000/api/health"
```

**预期返回：**
```json
{
  "success": true,
  "data": {
    "status": "healthy",
    "service": "CAN SLIM API Server",
    "database": "connected"
  }
}
```

### 3. 性能监控

**监控指标：**
- CPU 使用率（应 < 80%）
- 内存使用率（应 < 70%）
- 数据库连接数
- 请求响应时间
- 错误率（应 < 1%）

---

## 🔄 更新和回滚

### 更新流程

```bash
# 1. 备份当前代码
copy api_server.py api_server.py.backup

# 2. 拉取最新代码
git pull

# 3. 更新依赖（如有变化）
venv\Scripts\activate
pip install -r requirements-prod.txt --upgrade

# 4. 重启服务
# 停止当前服务（Ctrl+C）
# 重新启动
start_api_server_prod.bat

# 5. 验证服务
curl http://localhost:5000/api/health
```

### 回滚流程

```bash
# 1. 恢复备份代码
copy api_server.py.backup api_server.py

# 2. 重启服务
start_api_server_prod.bat

# 3. 验证服务
curl http://localhost:5000/api/health
```

---

## ❓ 常见问题

### 1. Waitress 未安装

**错误信息：**
```
❌ 错误：未安装 Waitress
请运行：pip install waitress
```

**解决方法：**
```bash
venv\Scripts\activate
pip install waitress
# 或重新安装所有依赖
pip install -r requirements-prod.txt
```

### 2. 数据库连接失败

**错误信息：**
```
ERROR - 数据库连接失败: Can't connect to MySQL server
```

**解决方法：**
1. 检查数据库是否启动
2. 验证 `database_config_multi.ini` 配置
3. 测试连接：`python api/database/database_config_manager.py test`
4. 检查防火墙/安全组设置

### 3. 端口被占用

**错误信息：**
```
OSError: [WinError 10048] 通常每个套接字地址只允许使用一次
```

**解决方法：**
```bash
# 查找占用进程
netstat -ano | findstr :5000

# 杀死进程（记下 PID）
taskkill /PID <PID> /F

# 或修改配置使用其他端口
```

### 4. 内存占用过高

**可能原因：**
- 数据库连接池配置过大
- Waitress 线程数过多
- 内存泄漏

**解决方法：**
1. 降低 `WAITRESS_THREADS`（从32降到16）
2. 降低 `DB_POOL_SIZE`（从10降到5）
3. 定期重启服务

---

## 📞 技术支持

如遇到问题，请提供以下信息：

1. **错误日志**：api_server.log 最后 50 行
2. **环境信息**：
   - Python 版本：`python --version`
   - 依赖版本：`pip list`
   - 系统信息：`systeminfo`（Windows）
3. **复现步骤**：详细描述如何触发问题
4. **配置文件**：database_config_multi.ini 和 .env（隐藏密码）

---

## 📚 相关文档

- [README.md](README.md) - 项目总体说明
- [api/database/database_config_manager.py](api/database/database_config_manager.py) - 数据库配置工具
- [.env.example](.env.example) - 环境变量配置示例

---

**最后更新**：2025-10-05
**适用版本**：v1.0+
