#!/bin/bash
# 本地开发服务器启动脚本

# 进入项目根目录
cd "$(dirname "$0")/.."

# 默认端口
PORT=${1:-8080}

echo "=========================================="
echo "  个人简历本地开发服务器"
echo "=========================================="
echo "项目目录: $(pwd)"
# WSL2 下 Windows 访问 localhost 可能不通（端口转发未生效或端口被系统保留），
# 因此优先打印 WSL 自身 IP；非 WSL 环境则回退到 localhost。
WSL_IP=$(hostname -I 2>/dev/null | awk '{print $1}')
if [ -n "$WSL_IP" ]; then
    echo "访问地址: http://$WSL_IP:$PORT/index.html"
    echo "备用地址: http://localhost:$PORT/index.html"
else
    echo "访问地址: http://localhost:$PORT/index.html"
fi
echo "按 Ctrl+C 停止服务器"
echo "=========================================="
echo ""

# 检查Python版本并启动服务器
if command -v python3 &> /dev/null; then
    echo "使用 Python3 启动禁缓存开发服务器..."
    python3 scripts/dev_server.py $PORT
elif command -v python &> /dev/null; then
    echo "使用 Python 启动禁缓存开发服务器..."
    python scripts/dev_server.py $PORT
else
    echo "错误: 未找到 Python，请先安装 Python"
    exit 1
fi
