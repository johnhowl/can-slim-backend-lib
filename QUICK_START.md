# CAN SLIM 后端快速启动指南

## 🚀 三种启动方式

### 方式一：一键部署（推荐 - 从零开始）

**适用场景**：第一次部署，或删除了 venv 后重新部署

```bash
# 双击运行或命令行执行
setup_and_start.bat
```

**自动完成**：
- ✅ 检查 Python 环境
- ✅ 创建虚拟环境（如不存在）
- ✅ 安装生产环境依赖
- ✅ 检查数据库配置
- ✅ 测试数据库连接
- ✅ 启动生产服务器

---

### 方式二：快速启动（推荐 - 日常使用）

**适用场景**：虚拟环境和依赖已安装，直接启动服务器

```bash
# 双击运行或命令行执行
start_api_server_prod.bat
```

**自动完成**：
- ✅ 检查虚拟环境（不存在则自动创建）
- ✅ 检查依赖（缺失则自动安装）
- ✅ 检查数据库配置文件
- ✅ 启动生产服务器

---

### 方式三：手动启动（高级用户）

**适用场景**：需要自定义参数或调试

```bash
# 1. 激活虚拟环境
venv\Scripts\activate

# 2. 启动生产服务器
python api_server.py

# 或启动开发服务器（不推荐生产使用）
python api_server.py --dev
```

---

## 📋 启动流程对比

| 步骤 | setup_and_start.bat | start_api_server_prod.bat | 手动启动 |
|------|---------------------|---------------------------|----------|
| 检查 Python | ✅ 自动 | ❌ 假设已安装 | ❌ 手动 |
| 创建虚拟环境 | ✅ 自动 | ✅ 自动 | ❌ 手动 |
| 安装依赖 | ✅ 自动 | ✅ 自动 | ❌ 手动 |
| 检查数据库配置 | ✅ 自动 | ✅ 自动 | ❌ 手动 |
| 测试数据库连接 | ✅ 自动 | ❌ 跳过 | ❌ 手动 |
| 启动服务器 | ✅ 自动 | ✅ 自动 | ✅ 手动 |
| **推荐场景** | **首次部署** | **日常启动** | **调试开发** |

---

## 🎯 使用建议

### 第一次部署

```bash
# 1. 配置数据库（必需）
# 编辑 api/database/database_config_multi.ini

# 2. 一键部署
setup_and_start.bat
```

### 日常启动

```bash
# 直接启动
start_api_server_prod.bat
```

### 更新代码后

```bash
# 如果依赖有变化，使用一键部署
setup_and_start.bat

# 如果只是代码更新，直接启动
start_api_server_prod.bat
```

---

## ✅ 启动成功标志

看到以下输出表示启动成功：

```
CAN SLIM 后端API服务器启动（生产模式）
============================================================
支持的接口:
   - GET  /api/health                    # 健康检查
   - POST /api/search_stocks             # 股票搜索
   ...
============================================================
服务地址: http://0.0.0.0:5000
日志文件: api_server.log
环境模式: 生产环境
WSGI服务器: Waitress

✅ 服务器已启动，按 Ctrl+C 停止...
============================================================
```

---

## 🔍 验证服务

**方法1：浏览器访问**
```
http://localhost:5000/api/health
```

**方法2：命令行测试**
```bash
curl http://localhost:5000/api/health
```

**预期返回**：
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

---

## ❓ 常见问题

### Q1: 双击 bat 文件闪退？

**原因**：Python 未安装或不在 PATH 中

**解决**：
1. 打开命令行窗口（cmd）
2. 输入 `python --version` 检查 Python
3. 如未安装，请先安装 Python 3.8+

### Q2: 提示虚拟环境创建失败？

**原因**：Python venv 模块未安装

**解决**：
```bash
# Ubuntu/Debian
sudo apt-get install python3-venv

# 或使用 virtualenv
pip install virtualenv
virtualenv venv
```

### Q3: 依赖安装很慢或失败？

**原因**：网络问题或 pip 源慢

**解决**：使用国内镜像源
```bash
# 方法1：临时使用
pip install -r requirements-prod.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 方法2：永久配置
pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

### Q4: 数据库连接测试失败？

**原因**：数据库配置错误或数据库未启动

**解决**：
1. 检查数据库是否启动
2. 编辑 `api/database/database_config_multi.ini`
3. 手动测试连接：
   ```bash
   python api/database/database_config_manager.py test
   ```

### Q5: 端口 5000 被占用？

**原因**：其他程序占用端口

**解决**：
```bash
# 查找占用进程
netstat -ano | findstr :5000

# 杀死进程（记录 PID）
taskkill /PID <PID> /F
```

---

## 📊 性能提示

### 针对您的硬件配置（R9 9950X3D）

1. **线程数优化**

   编辑 `api_server.py` 第 959 行：
   ```python
   threads=32,  # 16核心 × 2 = 32线程
   ```

2. **数据库连接池**

   编辑 `api/database/database_config_multi.ini`，或创建 `.env`：
   ```bash
   DB_POOL_SIZE=10
   ```

3. **内存监控**

   使用任务管理器监控 `python.exe` 进程：
   - 正常：< 500MB
   - 高负载：< 1GB

---

## 🔄 停止服务

**方法1：在运行窗口按 Ctrl+C**

**方法2：任务管理器结束进程**
- 找到 `python.exe` (命令行包含 api_server.py)
- 右键 -> 结束任务

**方法3：命令行杀死进程**
```bash
# 查找进程
tasklist | findstr python

# 杀死进程
taskkill /IM python.exe /F
```

---

## 📚 相关文档

- [README.md](README.md) - 完整文档
- [PRODUCTION_DEPLOYMENT.md](PRODUCTION_DEPLOYMENT.md) - 生产部署详解
- [DEPLOYMENT_CHECKLIST.md](DEPLOYMENT_CHECKLIST.md) - 部署检查清单

---

**最后更新**：2025-10-05
