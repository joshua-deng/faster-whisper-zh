#!/usr/bin/env python3
"""
faster-whisper 中文语音识别脚本

用法:
  python transcribe.py <audio_file> [options]
  python transcribe.py --batch <directory> [options]

选项:
  --model SIZE         模型大小: tiny, base, small, medium, large-v3 (默认: base)
  --format FORMAT      输出格式: text, json, srt (默认: text)
  --language LANG      语言代码 (默认: zh, 自动检测)
  --batch DIR          批处理目录模式
  --output FILE        输出文件路径 (可选)
  --device DEVICE      设备: cpu, cuda (默认: cpu)
  --compute-type TYPE  计算类型: int8, float16, float32 (默认: int8)

示例:
  python transcribe.py voice.ogg
  python transcribe.py voice.mp3 --model medium --format json
  python transcribe.py --batch /path/to/audio/files --format srt
  python transcribe.py voice.wav --output transcript.txt
"""

import sys
import time
import os
import json
import argparse
import glob
from pathlib import Path

# Global model cache to avoid reloading
_model_cache = {}

def get_model(model_size="base", device="cpu", compute_type="int8"):
    """获取模型，使用缓存避免重复加载"""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("错误: faster-whisper 未安装", file=sys.stderr)
        print("安装命令: pip install faster-whisper", file=sys.stderr)
        sys.exit(1)
    
    cache_key = f"{model_size}_{device}_{compute_type}"
    
    if cache_key not in _model_cache:
        print(f"正在加载模型 '{model_size}' (设备: {device}, 计算类型: {compute_type})...", file=sys.stderr)
        start = time.time()
        
        try:
            model = WhisperModel(
                model_size, 
                device=device, 
                compute_type=compute_type,
                download_root=os.path.expanduser("~/.cache/huggingface/hub")
            )
            load_time = time.time() - start
            print(f"模型加载完成 ({load_time:.1f}s)", file=sys.stderr)
            _model_cache[cache_key] = model
        except Exception as e:
            print(f"模型加载失败: {e}", file=sys.stderr)
            sys.exit(1)
    
    return _model_cache[cache_key]

def transcribe_file(audio_path, model, language="zh", format_type="text"):
    """转录单个音频文件"""
    if not os.path.exists(audio_path):
        return None, f"文件不存在: {audio_path}"
    
    print(f"正在转录: {audio_path}", file=sys.stderr)
    trans_start = time.time()
    
    try:
        # 转录参数优化中文识别
        segments, info = model.transcribe(
            audio_path,
            language=language,
            beam_size=5,
            vad_filter=True,  # 跳过静音部分提速
            vad_parameters=dict(min_silence_duration_ms=500),
            word_timestamps=True if format_type == "srt" else False,
            condition_on_previous_text=False,  # 避免幻觉
        )
        
        segments_list = list(segments)  # 转换为列表以便多次迭代
        trans_time = time.time() - trans_start
        
        # 输出统计信息
        print(f"转录完成 ({trans_time:.1f}s)", file=sys.stderr)
        print(f"检测语言: {info.language} (概率: {info.language_probability:.2f})", file=sys.stderr)
        print(f"音频时长: {info.duration:.1f}s", file=sys.stderr)
        
        # 根据格式返回结果
        if format_type == "text":
            return " ".join(segment.text.strip() for segment in segments_list), None
        
        elif format_type == "json":
            result = {
                "language": info.language,
                "language_probability": info.language_probability,
                "duration": info.duration,
                "segments": [
                    {
                        "start": segment.start,
                        "end": segment.end,
                        "text": segment.text.strip()
                    }
                    for segment in segments_list
                ]
            }
            return json.dumps(result, ensure_ascii=False, indent=2), None
        
        elif format_type == "srt":
            srt_lines = []
            for i, segment in enumerate(segments_list, 1):
                start_time = format_srt_time(segment.start)
                end_time = format_srt_time(segment.end)
                text = segment.text.strip()
                
                srt_lines.extend([
                    str(i),
                    f"{start_time} --> {end_time}",
                    text,
                    ""
                ])
            return "\n".join(srt_lines), None
        
        else:
            return None, f"不支持的输出格式: {format_type}"
            
    except Exception as e:
        return None, f"转录失败: {e}"

def format_srt_time(seconds):
    """将秒转换为SRT时间格式"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    seconds = seconds % 60
    return f"{hours:02d}:{minutes:02d}:{seconds:06.3f}".replace(".", ",")

def process_single_file(args):
    """处理单个文件"""
    model = get_model(args.model, args.device, args.compute_type)
    
    result, error = transcribe_file(
        args.audio_file, 
        model, 
        args.language, 
        args.format
    )
    
    if error:
        print(f"错误: {error}", file=sys.stderr)
        return 1
    
    # 输出结果
    if args.output:
        try:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(result)
            print(f"结果已保存到: {args.output}", file=sys.stderr)
        except Exception as e:
            print(f"保存文件失败: {e}", file=sys.stderr)
            return 1
    else:
        print(result)
    
    return 0

def process_batch(args):
    """批处理模式"""
    batch_dir = Path(args.batch)
    if not batch_dir.exists():
        print(f"错误: 目录不存在: {batch_dir}", file=sys.stderr)
        return 1
    
    # 支持的音频格式
    audio_patterns = ["*.wav", "*.mp3", "*.ogg", "*.m4a", "*.flac", "*.aac"]
    audio_files = []
    
    for pattern in audio_patterns:
        audio_files.extend(batch_dir.glob(pattern))
    
    if not audio_files:
        print(f"错误: 在 {batch_dir} 中未找到音频文件", file=sys.stderr)
        return 1
    
    print(f"找到 {len(audio_files)} 个音频文件", file=sys.stderr)
    
    # 加载模型一次，处理所有文件
    model = get_model(args.model, args.device, args.compute_type)
    
    success_count = 0
    for i, audio_file in enumerate(audio_files, 1):
        print(f"\n进度: {i}/{len(audio_files)}", file=sys.stderr)
        
        result, error = transcribe_file(
            str(audio_file), 
            model, 
            args.language, 
            args.format
        )
        
        if error:
            print(f"跳过 {audio_file.name}: {error}", file=sys.stderr)
            continue
        
        # 确定输出文件名
        if args.output:
            # 如果指定了输出文件，为每个文件添加编号或使用目录
            output_path = Path(args.output)
            if output_path.is_dir():
                output_file = output_path / f"{audio_file.stem}.{'json' if args.format == 'json' else 'srt' if args.format == 'srt' else 'txt'}"
            else:
                output_file = output_path.parent / f"{output_path.stem}_{i:03d}{output_path.suffix}"
        else:
            # 默认输出到音频文件同目录
            ext = "json" if args.format == "json" else "srt" if args.format == "srt" else "txt"
            output_file = audio_file.parent / f"{audio_file.stem}.{ext}"
        
        try:
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(result)
            print(f"保存: {output_file}", file=sys.stderr)
            success_count += 1
        except Exception as e:
            print(f"保存失败 {output_file}: {e}", file=sys.stderr)
    
    print(f"\n批处理完成: {success_count}/{len(audio_files)} 个文件成功", file=sys.stderr)
    return 0 if success_count > 0 else 1

def main():
    parser = argparse.ArgumentParser(
        description="faster-whisper 中文语音识别工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  %(prog)s voice.ogg
  %(prog)s voice.mp3 --model medium --format json
  %(prog)s --batch /path/to/audio/files --format srt
  %(prog)s voice.wav --output transcript.txt --language en
        """
    )
    
    # 输入选项
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("audio_file", nargs="?", help="输入音频文件")
    group.add_argument("--batch", help="批处理目录")
    
    # 模型选项
    parser.add_argument("--model", default="base", 
                       choices=["tiny", "base", "small", "medium", "large-v3"],
                       help="模型大小 (默认: base)")
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"],
                       help="计算设备 (默认: cpu)")
    parser.add_argument("--compute-type", default="int8", 
                       choices=["int8", "float16", "float32"],
                       help="计算精度 (默认: int8)")
    
    # 输出选项
    parser.add_argument("--format", default="text", 
                       choices=["text", "json", "srt"],
                       help="输出格式 (默认: text)")
    parser.add_argument("--output", help="输出文件路径")
    parser.add_argument("--language", default="zh", help="语言代码 (默认: zh)")
    
    args = parser.parse_args()
    
    # 验证参数
    if args.audio_file and not args.batch:
        if not os.path.exists(args.audio_file):
            print(f"错误: 文件不存在: {args.audio_file}", file=sys.stderr)
            return 1
    
    # 处理文件
    if args.batch:
        return process_batch(args)
    else:
        return process_single_file(args)

if __name__ == "__main__":
    sys.exit(main())