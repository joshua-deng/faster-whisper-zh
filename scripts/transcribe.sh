#!/bin/bash
# faster-whisper 中文语音识别 Bash 包装器
# 自动安装依赖并运行转录脚本

set -e

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log() {
    echo -e "${GREEN}[faster-whisper-zh]${NC} $1" >&2
}

warn() {
    echo -e "${YELLOW}[警告]${NC} $1" >&2
}

error() {
    echo -e "${RED}[错误]${NC} $1" >&2
}

# 检查 Python 版本
check_python() {
    if ! command -v python3 &> /dev/null; then
        error "Python 3 未安装"
        exit 1
    fi
    
    python_version=$(python3 -c "import sys; print('.'.join(map(str, sys.version_info[:2])))")
    log "检测到 Python $python_version"
    
    # 检查最低版本要求 (3.8+)
    if python3 -c "import sys; sys.exit(0 if sys.version_info >= (3,8) else 1)"; then
        log "Python 版本符合要求"
    else
        error "需要 Python 3.8 或更高版本，当前: $python_version"
        exit 1
    fi
}

# 安装 faster-whisper
install_faster_whisper() {
    log "检查 faster-whisper 安装状态..."
    
    if python3 -c "import faster_whisper" 2>/dev/null; then
        log "faster-whisper 已安装"
        return 0
    fi
    
    log "faster-whisper 未安装，开始安装..."
    
    # 尝试使用 pip 安装
    if command -v pip3 &> /dev/null; then
        pip_cmd="pip3"
    elif command -v pip &> /dev/null; then
        pip_cmd="pip"
    else
        error "pip 未找到，请手动安装 faster-whisper"
        echo "安装命令: python3 -m pip install faster-whisper"
        exit 1
    fi
    
    log "使用 $pip_cmd 安装 faster-whisper..."
    
    # 安装 faster-whisper 及其依赖
    if $pip_cmd install faster-whisper; then
        log "faster-whisper 安装成功"
    else
        error "faster-whisper 安装失败"
        warn "请尝试手动安装:"
        echo "  $pip_cmd install --upgrade pip"
        echo "  $pip_cmd install faster-whisper"
        exit 1
    fi
    
    # 验证安装
    if python3 -c "import faster_whisper; print(f'faster-whisper 版本: {faster_whisper.__version__}')" 2>/dev/null; then
        log "安装验证成功"
    else
        error "安装验证失败"
        exit 1
    fi
}

# 检查系统依赖
check_system_deps() {
    log "检查系统依赖..."
    
    # 检查是否需要额外的系统库 (主要是 Linux)
    if [[ "$OSTYPE" == "linux-gnu"* ]]; then
        # 检查必要的库文件
        if ! ldconfig -p | grep -q "libcublas"; then
            warn "CUDA 库未检测到，将使用 CPU 模式"
            warn "如需 GPU 加速，请安装 CUDA toolkit"
        fi
    fi
    
    log "系统依赖检查完成"
}

# 获取脚本目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRANSCRIBE_SCRIPT="$SCRIPT_DIR/transcribe.py"

# 显示使用帮助
show_help() {
    echo "faster-whisper 中文语音识别工具"
    echo ""
    echo "用法:"
    echo "  $0 <音频文件> [选项]"
    echo "  $0 --batch <目录> [选项]"
    echo ""
    echo "选项:"
    echo "  --model SIZE         模型大小: tiny, base, small, medium, large-v3"
    echo "  --format FORMAT      输出格式: text, json, srt"
    echo "  --language LANG      语言代码 (默认: zh)"
    echo "  --batch DIR          批处理目录模式"
    echo "  --output FILE        输出文件路径"
    echo "  --device DEVICE      设备: cpu, cuda"
    echo "  --compute-type TYPE  计算类型: int8, float16, float32"
    echo "  --skip-install       跳过依赖安装检查"
    echo "  --help               显示此帮助"
    echo ""
    echo "示例:"
    echo "  $0 voice.ogg"
    echo "  $0 voice.mp3 --model medium --format json"
    echo "  $0 --batch /path/to/audio --format srt"
    echo ""
}

# 解析参数
SKIP_INSTALL=false
ARGS=()

while [[ $# -gt 0 ]]; do
    case $1 in
        --help|-h)
            show_help
            exit 0
            ;;
        --skip-install)
            SKIP_INSTALL=true
            shift
            ;;
        *)
            ARGS+=("$1")
            shift
            ;;
    esac
done

# 如果没有参数，显示帮助
if [[ ${#ARGS[@]} -eq 0 ]]; then
    show_help
    exit 1
fi

# 检查转录脚本是否存在
if [[ ! -f "$TRANSCRIBE_SCRIPT" ]]; then
    error "转录脚本未找到: $TRANSCRIBE_SCRIPT"
    exit 1
fi

# 进行各种检查和安装
if [[ "$SKIP_INSTALL" != "true" ]]; then
    check_python
    check_system_deps
    install_faster_whisper
fi

# 运行转录脚本
log "启动语音转录..."
exec python3 "$TRANSCRIBE_SCRIPT" "${ARGS[@]}"