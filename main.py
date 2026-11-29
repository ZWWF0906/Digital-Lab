from __future__ import annotations

import argparse
import collections
import concurrent.futures
import hashlib
import io
import sys
import os
import time
import types

_project_root = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

_PY_MIN = (3, 7)


def _setup_windows_console():
    if sys.platform != "win32":
        return

    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    else:
        if sys.stdout.encoding.lower() in ("", "none", "ansi_x3.4-1968"):
            sys.stdout = io.TextIOWrapper(
                sys.stdout.buffer, encoding="utf-8", errors="replace"
            )
 # 强制 stdin 也为 UTF-8，防止 Electron 传入的中文被错误解码
    if hasattr(sys.stdin, "reconfigure"):
        try:
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    else:
        if sys.stdin.encoding.lower() in ("", "none", "ansi_x3.4-1968"):
            sys.stdin = io.TextIOWrapper(
                sys.stdin.buffer, encoding="utf-8", errors="replace"
            )            


def _safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", "utf-8") or "utf-8"
        safe_args = []
        for a in args:
            if isinstance(a, str):
                a = a.encode(enc, errors="replace").decode(enc, errors="replace")
            safe_args.append(a)
        print(*safe_args, **kwargs)


def _safe_input(prompt=""):
    try:
        if prompt:
            _safe_print(prompt, end="", flush=True)
        return sys.stdin.readline().strip()
    except (EOFError, KeyboardInterrupt):
        return ""


def _check_python():
    vi = sys.version_info[:2]
    if vi < _PY_MIN:
        sys.exit(
            "DigitalLab 需要 Python {}.{} 或更高版本，"
            "当前版本: {}.{}".format(*_PY_MIN, *vi)
        )


def _get_python_info():
    return "Python {}.{}.{} ({})".format(
        sys.version_info.major,
        sys.version_info.minor,
        sys.version_info.micro,
        sys.executable,
    )


def _get_system_info():
    if sys.platform == "win32":
        try:
            wv = sys.getwindowsversion()
            build = wv.build
            if build >= 22000:
                name = "Windows 11"
            else:
                name = "Windows 10"
            return "{} build {}".format(name, build)
        except Exception:
            return "Windows (未知版本)"
    return "{} {}".format(sys.platform, os.name)


def _cli_header():
    _safe_print("")
    _safe_print("=" * 56)
    _safe_print("    DigitalLab — 个人数字实验室")
    _safe_print("    {}  |  {}".format(_get_python_info(), _get_system_info()))
    _safe_print("-" * 56)
    _safe_print("    © 2026 ZWWF0906")
    _safe_print("=" * 56)


def _pause():
    _safe_print("")
    _safe_input("按回车键返回菜单...")
    _safe_print("")


# ============================================================
#  命令实现
# ============================================================

def cmd_init(_args=None):
    from core.config import get_config

    config = get_config()
    config.ensure_dirs()
    config.save()
    _safe_print("[OK] DigitalLab 已初始化")
    _safe_print("     根目录: {}".format(config.lab_root))
    _safe_print("     工具目录: {}".format(config.tools_dir))
    _safe_print("     日志目录: {}".format(config.logs_dir))
    _safe_print("     实验目录: {}".format(config.experiments_dir))
    _safe_print("     笔记目录: {}".format(config.notes_dir))
    _safe_print("     存档目录: {}".format(config.archive_dir))
    _safe_print("     接口目录: {}".format(config.interface_dir))


def cmd_status(_args=None):
    from core.config import get_config

    config = get_config()
    _safe_print("=== DigitalLab 系统状态 ===")
    _safe_print("")
    _safe_print("系统信息:")
    _safe_print("  {}".format(_get_python_info()))
    _safe_print("  {}".format(_get_system_info()))
    _safe_print("  控制台编码: {}".format(
        getattr(sys.stdout, "encoding", "unknown") or "unknown"
    ))
    _safe_print("")
    _safe_print("实验室:")
    _safe_print("  根目录: {}".format(config.lab_root))

    dirs = [
        ("tools",        config.tools_dir),
        ("logs",         config.logs_dir),
        ("experiments",  config.experiments_dir),
        ("notes",        config.notes_dir),
        ("archive",      config.archive_dir),
        ("interface",    config.interface_dir),
    ]
    for name, path in dirs:
        ok = os.path.isdir(path)
        tag = "[OK]" if ok else "[缺失]"
        _safe_print("  {:15s} {}  {}".format(name, tag, path))

    cf = config.config_file
    if os.path.exists(cf):
        _safe_print("")
        _safe_print("配置文件: {} [OK]".format(cf))
    else:
        _safe_print("")
        _safe_print("配置文件: {} [缺失]".format(cf))

    _safe_print("")
    _safe_print("运行设置:")
    _safe_print("  日志级别: {}".format(config.log_level))
    _safe_print("  自动整理: {}".format(
        "开启" if config.auto_organize_enabled else "关闭"
    ))
    _safe_print("  仪表盘: {}:{}".format(
        config.dashboard_host, config.dashboard_port
    ))
    _safe_print("  监控阈值: CPU>{}% / 内存>{}% / 磁盘>{}%".format(
        config.monitor_threshold_cpu,
        config.monitor_threshold_memory,
        config.monitor_threshold_disk,
    ))


def cmd_config(_args=None):
    from core.config import Config

    config = Config.load()
    config.ensure_dirs()
    config.save()
    _safe_print("[OK] 默认配置已保存到 {}".format(config.config_file))


def cmd_monitor(args=None):
    from core.config import get_config
    from core.monitor import (
        HAS_PSUTIL, format_report, format_live,
        init_db, collect_and_store, check_alerts, format_alerts,
        query_history, format_compare, enable_alert_test,
    )

    if not HAS_PSUTIL:
        _safe_print("[ERROR] 系统监控需要 psutil 库，请运行: pip install psutil")
        return

    cfg = get_config()

    daemon = getattr(args, "daemon", False)
    do_stop = getattr(args, "stop", False)
    do_daemon_status = getattr(args, "daemon_status", False)
    alert_test = getattr(args, "alert_test", False)
    compare = getattr(args, "compare", None)
    live = getattr(args, "live", False)
    interval = getattr(args, "interval", 2.0)

    if do_stop:
        from core.daemon import stop_daemon
        _safe_print(stop_daemon(cfg.monitor_pid_path))
        return

    if do_daemon_status:
        from core.daemon import daemon_status
        st = daemon_status(cfg.monitor_pid_path)
        if st["running"]:
            _safe_print("")
            _safe_print("=== 守护进程状态 ===")
            _safe_print("  PID:      {}".format(st["pid"]))
            _safe_print("  运行时长: {}".format(st["runtime"]))
            _safe_print("  采集次数: {}".format(st["collections"]))
            _safe_print("  首次采集: {}".format(st["first_snapshot"] or "无"))
            _safe_print("  最近采集: {}".format(st["last_snapshot"] or "无"))
            _safe_print("")
        else:
            _safe_print("[!] 守护进程未运行 ({})".format(st["reason"]))
        return

    if daemon:
        from core.daemon import start_daemon
        intv = int(interval) if interval > 1 else cfg.monitor_interval
        script = os.path.join(os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__)), "main.py")
        _safe_print(start_daemon(cfg.monitor_pid_path, script, intv))
        return

    if alert_test:
        enable_alert_test()
        init_db()
        cpu, mem, disk = collect_and_store()
        thresholds = cfg.get_thresholds()
        cooldown = cfg.monitor_alert_cooldown
        alerts = check_alerts(cpu, mem, disk, thresholds, cooldown)
        _safe_print("")
        _safe_print("=== 告警测试 ===")
        _safe_print("  当前值: CPU {:.1f}% / 内存 {:.1f}% / 磁盘 {:.1f}%".format(cpu, mem, disk))
        _safe_print("  阈值:   CPU {}% / 内存 {}% / 磁盘 {}%".format(
            thresholds["cpu"], thresholds["memory"], thresholds["disk"]
        ))
        _safe_print(format_alerts(alerts))
        return

    init_db()
    cpu, mem, disk = collect_and_store()
    thresholds = cfg.get_thresholds()
    cooldown = cfg.monitor_alert_cooldown

    compare_text = ""
    if compare:
        period_seconds = {"7d": 604800, "24h": 86400, "1h": 3600, "30m": 1800}
        secs = period_seconds.get(compare, 86400)
        label = {"7d": "7 天前", "24h": "24 小时前", "1h": "1 小时前", "30m": "30 分钟前"}.get(compare, compare)
        history = query_history(secs)
        compare_text = format_compare(cpu, mem, disk, history, label)

    if live:
        _safe_print("正在启动实时监控 (Ctrl+C 退出)...")
        _safe_print("")
        try:
            import time
            while True:
                sys.stdout.write("\033[2J\033[H")
                sys.stdout.flush()
                _safe_print(format_live())
                sys.stdout.flush()
                time.sleep(interval)
        except KeyboardInterrupt:
            _safe_print("")
            _safe_print("监控已停止。")
    else:
        if compare_text:
            _safe_print(compare_text)
            _safe_print("")
        else:
            alerts = check_alerts(cpu, mem, disk, thresholds, cooldown)
            _safe_print(format_alerts(alerts))

        _safe_print(format_report())


def cmd_report(args=None):
    from core.reporter import generate_report, format_terminal_summary, HAS_MPL

    if not HAS_MPL:
        _safe_print("[WARN] matplotlib 未安装，将生成纯文本报告（无图表）。")
        _safe_print("       安装: pip install matplotlib")

    source = getattr(args, "source", "monitor")
    if source != "monitor":
        _safe_print("[!] 当前仅支持 --source monitor")
        return

    days = getattr(args, "days", None)
    hours = getattr(args, "hours", None)
    if hours is not None:
        seconds = int(hours) * 3600
    elif days is not None:
        seconds = int(days) * 86400
    else:
        seconds = 86400

    result = generate_report(seconds)
    _safe_print(format_terminal_summary(result))


def cmd_launcher(args=None):
    from core.launcher import show_menu, launch, add_shortcut, remove_shortcut

    name = getattr(args, "name", None)
    path = getattr(args, "path", None)
    remove = getattr(args, "remove", None)
    add = getattr(args, "add", None)

    if remove:
        _safe_print(remove_shortcut(remove))
        return
    if add and path:
        _safe_print(add_shortcut(add, path))
        return
    if add:
        _safe_print("[!] --add 需要同时指定 --path")
        return

    menu_text = show_menu()
    _safe_print(menu_text)

    if "暂无" in menu_text:
        _pause()
        return

    try:
        choice = _safe_input("请输入序号启动 (0 返回) > ").strip()
        idx = int(choice)
        if idx == 0:
            return
        _safe_print(launch(idx))
    except ValueError:
        _safe_print("[!] 请输入数字序号")

    _pause()



def cmd_snapshot(args=None):
    from core.snapshot import create_snapshot, list_snapshots, compare_snapshots
    from core.snapshot import delete_snapshot, report_snapshot

    if args is None or (hasattr(args, 'subcommand') and args.subcommand is None):
        args = types.SimpleNamespace(subcommand="create", note="", snap_id1=None, snap_id2=None)

    sub = args.subcommand if hasattr(args, 'subcommand') else "create"

    if sub == "list":
        snaps = list_snapshots()
        if not snaps:
            _safe_print("")
            _safe_print("  暂无快照。使用 'dlab snapshot' 创建第一个快照。")
            return
        _safe_print("")
        _cli_header()
        _safe_print("  {:<24s}  {:<20s}  {:<30s}  {:>8s} {:>8s} {:>8s}".format(
            "ID", "时间", "备注", "CPU%", "内存%", "磁盘%"))
        _safe_print("  " + "-" * 100)
        for s in snaps:
            ts = s["timestamp"][:16].replace("T", " ")
            note = s.get("note", "")[:28]
            perf = s.get("performance", {})
            cpu = perf.get("cpu", {}).get("current", "-")
            mem = perf.get("memory", {}).get("current", "-")
            disk = perf.get("disk", {}).get("current", "-")
            _safe_print("  {:<24s}  {:<20s}  {:<30s}  {:>7.1f}% {:>7.1f}% {:>7.1f}%".format(
                s["id"], ts, note, cpu if isinstance(cpu, (int, float)) else 0,
                mem if isinstance(mem, (int, float)) else 0,
                disk if isinstance(disk, (int, float)) else 0))
        _safe_print("")
        _safe_print("  [命令] dlab snapshot compare <id1> <id2>  -- 对比快照")
        _safe_print("  [命令] dlab snapshot delete <id>             -- 删除快照")
        _safe_print("  [命令] dlab snapshot report <id>             -- 生成 HTML 报告")

    elif sub == "delete":
        sid = args.snap_id1 or ""
        if not sid:
            _safe_print("[!] 用法: dlab snapshot delete <snap-id>")
            return
        if delete_snapshot(sid):
            _safe_print("[OK] 已删除: {}".format(sid))
        else:
            _safe_print("[!] 未找到快照: {}".format(sid))

    elif sub == "report":
        sid = args.snap_id1 or ""
        if not sid:
            _safe_print("[!] 用法: dlab snapshot report <snap-id>")
            return
        path = report_snapshot(sid)
        if path:
            _safe_print("[OK] 报告已生成: {}".format(path))
        else:
            _safe_print("[!] 未找到快照: {}".format(sid))

    elif sub == "compare":
        a = args.snap_id1 or ""
        b = args.snap_id2 or ""
        if not a or not b:
            _safe_print("[!] 用法: dlab snapshot compare <id1> <id2>")
            return
        diff = compare_snapshots(a, b)
        if diff.get("error"):
            _safe_print("[!] {}".format(diff["error"]))
            return
        _safe_print("")
        _cli_header()
        _safe_print("  对比: {}  vs  {}".format(diff["id1"], diff["id2"]))
        _safe_print("  {}  →  {}".format(diff["ts1"][:19], diff["ts2"][:19]))
        _safe_print("")
        _safe_print("  {:>8s}  {:>10s}  {:>10s}  {}".format("指标", diff["id1"][:10], diff["id2"][:10], "变化"))
        _safe_print("  " + "-" * 56)
        for label in ["CPU", "内存", "磁盘"]:
            d = diff[label]
            for sub_label in ["current", "avg", "peak"]:
                v1, v2, arrow = d[sub_label]
                _safe_print("  {:<6s}{:<4s}  {:>6.1f}%    {:>6.1f}%    {}".format(
                    label, sub_label, v1, v2, arrow))
        if diff.get("service_changes"):
            _safe_print("")
            _safe_print("  --- 服务变更 ---")
            for sv in diff["service_changes"]:
                arrow = "→ Running" if sv["after"] == "Running" else "→ Stopped"
                _safe_print("  {} : {} {}".format(sv["name"], sv["before"], arrow))
        else:
            _safe_print("")
            _safe_print("  服务状态: 无变化")
        if diff.get("config_changes"):
            _safe_print("")
            _safe_print("  --- 配置变更 ---")
            for c in diff["config_changes"]:
                _safe_print("  {}".format(c))
        _safe_print("")

    else:
        _safe_print("")
        note = args.note if hasattr(args, 'note') else ""
        if not note:
            note = _safe_input("  备注 (可选, 直接回车跳过): ").strip()
        snap = create_snapshot(note)
        _safe_print("")
        _safe_print("[OK] 快照已创建: {}".format(snap["id"]))
        perf = snap["performance"]
        _safe_print("  CPU  {:.1f}%  |  内存 {:.1f}%  |  磁盘 {:.1f}%".format(
            perf["cpu"]["current"], perf["memory"]["current"], perf["disk"]["current"]))
        _safe_print("  数据点: {}".format(perf["cpu"].get("data_points", 0)))


def _kill_orphan_backends():
    """终止父进程已消失的同名 backend 进程（1.5.1 清理项）。

    PyInstaller onefile 的父子进程在被 taskkill /T 漏掉时会残留：每个孤儿都持有
    自己的会话缓冲与采集线程，长期堆积既占内存又重复轮询。这里只处理"父进程已不存在"
    的 backend，绝不碰当前进程自身与其祖先链。
    """
    try:
        import os as _os
        import psutil
    except Exception:
        return 0
    me = _os.getpid()
    killed = 0
    try:
        for proc in psutil.process_iter(["pid", "name", "ppid"]):
            try:
                pid = proc.info.get("pid")
                name = (proc.info.get("name") or "").lower()
                if not pid or pid == me:
                    continue
                if "backend" not in name:
                    continue
                ppid = proc.info.get("ppid") or 0
                if ppid and ppid != me and psutil.pid_exists(ppid):
                    continue          # 父进程健在：属于正常运行的实例
                victims = proc.children(recursive=True) + [proc]
                for v in victims:
                    try:
                        v.terminate()
                    except Exception:
                        pass
                gone, alive = psutil.wait_procs(victims, timeout=3)
                for v in alive:
                    try:
                        v.kill()
                    except Exception:
                        pass
                killed += len(victims)
            except Exception:
                continue
    except Exception:
        return killed
    return killed


def cmd_json_mode():
    """JSON 行协议模式：通过 stdin/stdout 与 Electron 主进程通信。"""
    import json
    import threading
    import os as _os

    # 清理上一次异常退出留下的孤儿 backend（在启动采集线程之前做）
    try:
        _killed = _kill_orphan_backends()
        if _killed:
            print("orphan backend cleaned: %d" % _killed, file=sys.stderr, flush=True)
    except Exception:
        pass

    # BB-C1-01-R1：统一迁移 legacy config.json + user_config.json；失败时运行时阻断。
    try:
        from core import secret_store as _secret_store
        _mig = _secret_store.ensure_credentials_ready()
        if not _mig.get("ok"):
            _health = _secret_store.credential_health()
            _scope_errors = []
            for _scope in ("ai", "auth_token", "nas"):
                _state = (_health.get("scopes") or {}).get(_scope) or {}
                if _state.get("ok") is False:
                    _scope_errors.append("%s:%s" % (_scope, _state.get("state", "error")))
            print("credential migration blocked: %s; scopes=%s" %
                  (_mig.get("error", "failed"), ",".join(_scope_errors) or "unknown"),
                  file=sys.stderr, flush=True)
    except Exception:
        pass

    # 初始化
    from core.config import get_config
    from core.collector import start_collector
    from core.system_state import system_state

    cfg = get_config()
    start_collector()

    # 启动 NAS 远程监控
    from core.nas_monitor import start_nas_monitor, stop_nas_monitor, sanitize_nas_state
    import atexit
    start_nas_monitor()
    atexit.register(stop_nas_monitor)

    # ── stdout 锁：防止主循环状态推送与命令响应交织导致 JSON 解析失败 ──
    _stdout_lock = threading.Lock()

    def _safe_print(*args, **kwargs):
        """线程安全的 stdout 输出"""
        with _stdout_lock:
            print(*args, **kwargs)

    # 缓存最新硬件数据
    _latest_hardware = None
    _latest_processes = []

    def _format_state():
        nonlocal _latest_hardware, _latest_processes
        snap = system_state.snapshot()
        monitor = snap.get("monitor", {})
        hw = snap.get("hardware", {})

        # 硬件数据只在首次或变化时更新
        if hw and hw != _latest_hardware:
            _latest_hardware = hw

        procs = monitor.get("processes", [])
        if procs:
            _latest_processes = procs[:15]

        cpu_raw = monitor.get("cpu", 0)
        memory_raw = monitor.get("memory", 0)
        disk_raw = monitor.get("disk", 0)
        # system_state 存储格式为 {"value": x, "ts": t}，需要解包
        cpu = cpu_raw.get("value", 0) if isinstance(cpu_raw, dict) else cpu_raw
        memory = memory_raw.get("value", 0) if isinstance(memory_raw, dict) else memory_raw
        disk = disk_raw.get("value", 0) if isinstance(disk_raw, dict) else disk_raw

        payload = {
            "monitor": {
                "cpu": round(cpu, 1) if isinstance(cpu, (int, float)) else 0,
                "memory": round(memory, 1) if isinstance(memory, (int, float)) else 0,
                "disk": round(disk, 1) if isinstance(disk, (int, float)) else 0,
                "network_speed": monitor.get("network_speed", 0) if isinstance(monitor.get("network_speed"), (int, float)) else 0,
                "processes": [
                    {
                        "pid": p.get("pid", 0),
                        "name": p.get("name", ""),
                        "cpu": round(p.get("cpu", 0), 1),
                        "memory": round(p.get("memory", 0), 1),
                        "rss": p.get("memory_bytes", 0),
                    }
                    for p in _latest_processes
                ],
            },
            "hardware": _format_hardware(_latest_hardware),
            "nas": sanitize_nas_state(snap.get("nas", {})),
            # 告警通知（阶段 1.4）：只带最近 5 条，随状态帧下发；前端按 seq 去重
            "alerts": monitor.get("alerts_history", [])[-5:],
        }
        return payload

    def _format_hardware(hw):
        if not hw:
            return None
        result = {}
        cpu = hw.get("cpu")
        if cpu:
            result["cpu"] = {
                "model": cpu.get("model", "") or cpu.get("short_model", ""),
                "cores": cpu.get("cores", 0),
                "threads": cpu.get("threads", 0),
                "freq_current": cpu.get("freq_current", ""),
            }
        gpu = hw.get("gpu")
        if gpu:
            result["gpu"] = {
                "name": gpu.get("short_name", "") or gpu.get("name", ""),
                "vram_gb": gpu.get("vram_gb", 0),
                "vram_type": gpu.get("vram_type", ""),
                "utilization": gpu.get("utilization", 0),
            }
        mem = hw.get("memory")
        if mem:
            result["memory"] = {
                "total_gb": mem.get("total_gb", 0),
                "type": mem.get("type", ""),
                "frequency": mem.get("frequency", ""),
                "available_gb": mem.get("available_gb", 0),
            }
        disk = hw.get("disk")
        if disk:
            partitions = []
            for part in (disk.get("partitions") or [])[:16]:
                if not isinstance(part, dict):
                    continue
                partitions.append({
                    "letter": part.get("letter", ""),
                    "total_gb": part.get("total_gb", 0),
                    "free_gb": part.get("free_gb", 0),
                    "label": part.get("label", ""),
                })
            result["disk"] = {
                "model": disk.get("model", ""),
                "capacity_gb": disk.get("capacity_gb", 0),
                "type": disk.get("type", ""),
                "partitions": partitions,
            }
        sys_info = hw.get("system")
        if sys_info:
            result["system"] = {
                "os": sys_info.get("os", ""),
                "edition": sys_info.get("edition", ""),
            }
        return result if result else None

    # ── 终端会话管理 ──
    _terminal_sessions = {}
    _terminal_lock = threading.Lock()
    # 每个会话保留最近 256KB 输出：前端重附着（切面板回来、面板重建、语言切换）时回放，
    # 保证"保活"不依赖前端 DOM 是否还在。
    _TERMINAL_BUFFER_LIMIT = 256 * 1024
    # ── 阻塞型命令的独立线程池（1.5.1）──
    # SSH 建链最长要等 10~30 秒、连通性测试最长 15 秒；放在 stdin 分发线程里同步执行会
    # 把后续所有命令（get_config / chat_history_* / terminal_* …）一起卡住。
    # 这里改为线程池执行 + 立即返回 pending，结果通过异步事件回传（同 requestId）。
    _io_pool = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="dl-io")
    _io_pending = 0
    _io_pending_lock = threading.Lock()
    _IO_PENDING_MAX = 8     # 挂起任务上限，超出直接拒绝，避免无限堆积

    def _io_submit(kind, request_id, fn, event_type):
        """把阻塞型任务交给线程池；立即返回 pending，完成时推一条 event_type 事件。"""
        import json as _json
        nonlocal _io_pending
        with _io_pending_lock:
            if _io_pending >= _IO_PENDING_MAX:
                return {"ok": False, "pending": False,
                        "error": {"code": "io.err.busy", "params": {"kind": kind}}}
            _io_pending += 1

        def _worker():
            nonlocal _io_pending
            try:
                result = fn()
            except Exception as _e:
                result = {"ok": False, "error": {"code": "io.err.internal", "params": {"detail": str(_e)}}}
            finally:
                with _io_pending_lock:
                    _io_pending -= 1
            try:
                payload = {"type": event_type, "requestId": request_id, "data": result}
                _safe_print(_json.dumps(payload, ensure_ascii=False), flush=True)
            except Exception:
                pass

        try:
            _io_pool.submit(_worker)
        except Exception as _e:
            with _io_pending_lock:
                _io_pending -= 1
            return {"ok": False, "pending": False,
                    "error": {"code": "io.err.submitFailed", "params": {"detail": str(_e)}}}
        return {"ok": True, "pending": True, "kind": kind}

    def _send_terminal_output(session_id, data):
        """向 stdout 推送终端输出，同时写入该会话的环形缓冲。"""
        with _terminal_lock:
            sess = _terminal_sessions.get(session_id)
            if sess is not None:
                buf = sess.get("buffer")
                if buf is None:
                    buf = collections.deque()
                    sess["buffer"] = buf
                buf.append(data)
                size = sess.get("buffer_size", 0) + len(data)
                while size > _TERMINAL_BUFFER_LIMIT and buf:
                    size -= len(buf.popleft())
                sess["buffer_size"] = size
        msg = json.dumps({"session_id": session_id, "data": data}, ensure_ascii=False)
        _safe_print(msg, flush=True)

    def _handle_terminal_input(session_id, data):
        """前端输入 → SSH stdin，单向转发，后端不做任何回显。"""
        with _terminal_lock:
            sess = _terminal_sessions.get(session_id)
        if not sess or not sess.get("channel"):
            return
        try:
            sess["channel"].sendall(data.encode("utf-8"))
        except Exception:
            pass

    def _handle_terminal_resize(session_id, cols, rows):
        """真实调用 resize_pty，保持远端 shell 与前端 xterm 格尺寸一致。"""
        with _terminal_lock:
            sess = _terminal_sessions.get(session_id)
        if not sess or not sess.get("channel"):
            return
        try:
            sess["channel"].resize_pty(width=int(cols or 80), height=int(rows or 24))
        except Exception:
            pass

    def _handle_terminal_close(session_id):
        with _terminal_lock:
            sess = _terminal_sessions.pop(session_id, None)
        if not sess:
            return
        if sess.get("channel"):
            try:
                sess["channel"].close()
            except Exception:
                pass
        if sess.get("client"):
            try:
                sess["client"].close()
            except Exception:
                pass

    def _terminal_session_alive(sess) -> bool:
        """会话是否仍可交互：channel 存在且未关闭。"""
        if not isinstance(sess, dict):
            return False
        channel = sess.get("channel")
        if channel is None:
            return False
        try:
            return not channel.closed
        except Exception:
            return False

    def _handle_terminal_list():
        """列出后端存活会话，供前端在重附着前确认会话是否还在。"""
        with _terminal_lock:
            items = list(_terminal_sessions.items())
        result = []
        for sid, sess in items:
            result.append({
                "session_id": sid,
                "host": sess.get("host", ""),
                "type": sess.get("type", "ssh"),
                "alive": _terminal_session_alive(sess),
                "buffer_bytes": int(sess.get("buffer_size", 0) or 0),
            })
        result.sort(key=lambda it: it.get("session_id", ""))
        return {"sessions": result, "count": len(result)}

    def _handle_terminal_attach(session_id):
        """重附着：确认会话仍在，并返回环形缓冲内容供前端回放。"""
        with _terminal_lock:
            sess = _terminal_sessions.get(session_id)
            if sess is not None:
                buffer_text = "".join(sess.get("buffer") or [])
                alive = _terminal_session_alive(sess)
                host = sess.get("host", "")
            else:
                buffer_text = ""
                alive = False
                host = ""
        if sess is None:
            return {"ok": False, "alive": False, "session_id": session_id,
                    "error": {"code": "term.err.sessionGone", "params": {}}}
        return {"ok": True, "alive": alive, "session_id": session_id, "host": host,
                "buffer": buffer_text}

    def _ssh_terminal_connect(host, port, cols, rows):
        """同步建链（真正会阻塞的部分）。host 参数实际是设备名称（name），按名称匹配配置后取 IP 连接。

        标准 paramiko 会话建立（参考 webssh / paramiko-shell 成熟写法）：
        - PTY 尺寸采用前端建立会话时提供的真实 cols/rows，不硬编码
        - SSH stdout 原样转发到前端，不附加任何字符
        - SSH stderr 单独排空，不混入终端输出
        """
        import uuid
        from core import secret_store as _ss
        sid = str(uuid.uuid4())[:8]
        try:
            import paramiko
            # 从 config.json + user_config.json 读取 NAS 设备凭据
            nas_devices = _get_nas_devices()
            # 按设备名称匹配（name），不是 host IP
            device = next((d for d in nas_devices if d.get("name") == host), None)
            if not device:
                state = _ss.nas_device_credential_state(host)
                code = ("term.err.credentialUnavailable" if state == "unusable"
                        else "term.err.deviceNotConfigured")
                return {"error": {"code": code, "params": {"host": host}}}
            username = device.get("username", "")
            password = device.get("password", "")
            if not username:
                return {"error": {"code": "term.err.deviceUserMissing", "params": {"host": host}}}

            # 使用设备配置中的实际 IP 和端口进行 SSH 连接
            ssh_host = device.get("host", host)
            ssh_port = int(device.get("port", 22)) if device.get("port") else 22

            # P0（S1）：统一通过信任库建链；未信任/指纹变化在认证之前中止
            try:
                client = _ssh_trust.connect_ssh(
                    ssh_host, ssh_port, username, password,
                    timeout=10, banner_timeout=10, auth_timeout=10,
                )
            except _ssh_trust.UntrustedHost as e:
                return {"error": {"code": e.code, "params": {
                    "host": ssh_host, "port": ssh_port,
                    "fingerprint": e.params.get("fingerprint", "")}}}
            except _ssh_trust.HostKeyChanged as e:
                return {"error": {"code": e.code, "params": {
                    "host": ssh_host, "port": ssh_port,
                    "old_fingerprint": e.params.get("old_fingerprint", ""),
                    "new_fingerprint": e.params.get("new_fingerprint", "")}}}

            # 会话建立即使用前端真实尺寸，消除连接后再 resize 的首屏错位窗口期
            channel = client.invoke_shell(
                term="xterm-256color",
                width=int(cols or 80),
                height=int(rows or 24),
            )
            channel.settimeout(None)  # 阻塞读，替代忙轮询
            try:
                client.get_transport().set_keepalive(30)
            except Exception:
                pass

            with _terminal_lock:
                _terminal_sessions[sid] = {
                    "type": "ssh",
                    "proc": None,
                    "host": host,
                    "client": client,
                    "channel": channel,
                    "buffer": collections.deque(),
                    "buffer_size": 0,
                }

            def _stdout_reader():
                """远端 SSH stdout → 前端，按块原样转发，不附加任何字符。"""
                try:
                    while not channel.closed:
                        chunk = channel.recv(65536)
                        if not chunk:
                            break
                        _send_terminal_output(sid, chunk.decode("utf-8", errors="replace"))
                except Exception:
                    pass
                finally:
                    _handle_terminal_close(sid)
                    # 后端侧 channel 关闭时主动通知主进程，避免 Terminal 窗口
                    # 在 SSH 已断开后仍显示 Connected。
                    _safe_print(json.dumps({
                        "session_id": sid,
                        "closed": True,
                        "reason": "backend_disconnected",
                    }, ensure_ascii=False), flush=True)

            def _stderr_drainer():
                """排空远端 SSH stderr（仅丢弃），防止 stderr 缓冲积压阻塞通道。"""
                try:
                    while not channel.closed:
                        if not channel.recv_stderr(4096):
                            break
                except Exception:
                    pass

            threading.Thread(target=_stdout_reader, daemon=True).start()
            threading.Thread(target=_stderr_drainer, daemon=True).start()
            return {"session_id": sid}
        except Exception as e:
            return {"error": str(e)}

    def _handle_ssh_terminal_init(host, port, cols, rows, request_id=None, async_mode=False):
        """SSH 建链入口。

        async_mode=False（旧前端）：保持原行为，同步返回 {"session_id"} 或 {"error"}。
        async_mode=True（1.5.1 前端）：立即返回 {"ok": True, "pending": True}，
        建链结果通过 terminal_connect_result 事件回传，携带同一个 requestId，
        stdin 分发线程因此不再被最长达 30 秒的网络等待占住。
        """
        if not async_mode:
            return _ssh_terminal_connect(host, port, cols, rows)

        def _job():
            result = _ssh_terminal_connect(host, port, cols, rows)
            if isinstance(result, dict) and result.get("session_id"):
                return {"ok": True, "host": host, "session_id": result["session_id"], "error": None}
            err = result.get("error") if isinstance(result, dict) else None
            return {"ok": False, "host": host, "session_id": None,
                    "error": err or {"code": "term.error.unknown", "params": {}}}

        return _io_submit("ssh_terminal_init", request_id, _job, "terminal_connect_result")

    # ── 构建 AI 系统上下文：将实时系统状态格式化为文本，注入 AI 对话 ──

    # 控制字符表：0x00-0x1F 与 0x7F-0x9F 一律替换为空格，杜绝 NUL/控制字符进入模型上下文
    _CTRL_TABLE = dict.fromkeys(list(range(0x00, 0x20)) + list(range(0x7F, 0xA0)), 0x20)

    def _clean_text(v, max_len=80):
        """字段安全清洗：过滤 None、str 转换、去控制字符与代理区字符、限长。"""
        if v is None:
            return ""
        s = str(v)
        s = s.translate(_CTRL_TABLE)
        if any(0xD800 <= ord(c) <= 0xDFFF for c in s):
            s = s.encode("utf-8", errors="replace").decode("utf-8", errors="replace")
        s = s.replace("\ufffd", "")
        s = " ".join(s.split())
        return s[:max_len] if max_len and len(s) > max_len else s

    def _num(v, default=0.0):
        """数值安全转换：dict(含 value) / int / float / 数字字符串均可，其余返回默认值。"""
        vv = v.get("value", 0) if isinstance(v, dict) else v
        if isinstance(vv, bool):
            return default
        if isinstance(vv, (int, float)):
            return float(vv)
        try:
            return float(str(vv).replace("%", "").strip())
        except Exception:
            return default

    _AI_MAX_HISTORY = 16  # 发送给模型的历史消息条数上限，防止长对话上下文膨胀或脏数据回灌
    _AI_MEMORY_LIMIT = 10  # 注入 system 提示的长期记忆条数上限

    # ── 提示词多语表（阶段 4b 双语 → 本轮加日语）──
    # 规则：下面每一张表都按 lang 二选一，同一次请求的 system 消息里
    # 绝不允许同时出现两种语言的规则（整体替换，不是叠加）。
    # lang 由前端 ai_chat 请求携带；未知值或缺省（旧前端/旧 preload）一律回退中文。
    _AI_LANG_FALLBACK = "zh-CN"
    # 静态段（前缀缓存友好）：同一 lang 与同一记忆开关下逐字节稳定，永远排在动态系统状态之前
    _AI_HEADER = {
        "zh-CN": ("你是 DigitalLab 的 AI 助手，必须始终使用简体中文回答用户问题。\n"
                  "本次请求末尾会附上实时系统状态，回答时可以直接引用。"),
        "en-US": ("You are the DigitalLab AI assistant. You must always respond in English.\n"
                  "The real-time system status for this request is appended at the end; use it directly when answering."),
        "ja-JP": ("あなたは DigitalLab の AI アシスタントです。必ず日本語で回答してください。\n"
                  "このリクエストの末尾にリアルタイムなシステム状態を添付します。回答時にそのまま参照してください。"),
    }
    # 动态段（数据不可用时替换系统状态正文）：只含本次请求的动态事实，不含角色与规则
    _AI_HEADER_NO_DATA = {
        "zh-CN": ("当前系统状态数据不可用。如果用户询问电脑、设备、NAS、性能等相关信息，"
                  "请明确告诉用户暂时无法获取系统数据，不要编造数据。"),
        "en-US": ("Real-time system status data is currently unavailable. If the user asks about the computer, "
                  "devices, NAS, performance or similar, say clearly that the data cannot be fetched right now "
                  "and do not make anything up."),
        "ja-JP": ("現在、システム状態のデータを取得できません。パソコン、デバイス、NAS、性能などについて"
                  "質問された場合は、データを取得できないことをはっきり伝え、推測で答えないでください。"),
    }
    _AI_TRAILER = {
        "zh-CN": ("\n当用户询问电脑、设备、NAS、性能等相关问题时，直接引用末尾附上的实时系统状态回答。\n"
                  "如果系统状态数据不可用，明确告诉用户暂时无法获取，不要编造数据。"),
        "en-US": ("\nWhen the user asks about the computer, devices, NAS, performance or similar, answer by "
                  "quoting the real-time system status appended at the end.\n"
                  "If the system status data is unavailable, say so clearly and do not make anything up."),
        "ja-JP": ("\nパソコン、デバイス、NAS、性能などについて質問された場合は、末尾に添付されたリアルタイムな"
                  "システム状態を引用して回答してください。\n"
                  "システム状態のデータを取得できない場合は、その旨をはっきり伝え、推測で答えないでください。"),
    }
    # 动态段小标题：动态系统状态整体后置，保证静态段逐字节稳定（前缀缓存）
    _AI_STATUS_LEAD = {
        "zh-CN": "以下是本次请求的实时系统状态：",
        "en-US": "Real-time system status for this request:",
        "ja-JP": "このリクエストのリアルタイムなシステム状態：",
    }
    # 输出格式约束：原前端 system 消息会被本侧剔除，格式要求统一由 Python 侧下发
    _AI_FORMAT_RULES = {
        "zh-CN": ("输出格式要求：只使用纯文本，不要使用 Markdown 或 HTML，不要使用反引号与星号加粗；"
                  "如需列举，使用纯文本编号或缩进；代码或命令用引号包裹；数学公式用纯文本表达。"),
        "en-US": ("Output format: plain text only — no Markdown or HTML, no backticks and no asterisk bold. "
                  "For lists use plain-text numbering or indentation; wrap code or commands in quotes; "
                  "write formulas in plain text."),
        "ja-JP": ("出力形式の指定：プレーンテキストのみを使用し、Markdown や HTML は使わないでください。"
                  "バッククォートやアスタリスクによる太字も使わないでください。箇条書きはプレーンテキストの番号か"
                  "インデントで示し、コードやコマンドは引用符で囲み、数式はプレーンテキストで表してください。"),
    }
    # 记忆指令：仅在 ai.memory.enabled 开启时追加到 system 提示末尾
    # 标记按语言选择：中文 [记忆]xx[/记忆]，英文与日文都用 <mem>xx</mem>
    _AI_MEMORY_INSTRUCTION = {
        "zh-CN": ("记忆标记：如果用户表达了值得长期记住的偏好或设定（如称呼、设备名、使用习惯），"
                  "在回复最后另起一行写 [记忆]xx[/记忆]，xx 换成你要记的具体信息，"
                  "例如 [记忆]用户喜欢深色主题[/记忆]。没有则不要写这个标记。"),
        "en-US": ("Memory marker: if the user states a preference or setting worth remembering long term "
                  "(a form of address, a device name, a habit), add one extra last line with <mem>xx</mem>, "
                  "replacing xx with the exact information to remember, for example "
                  "<mem>The user prefers the dark theme</mem>. If there is nothing to remember, do not write the marker."),
        "ja-JP": ("記憶マーカー：ユーザーが長期的に覚えておくべき好みや設定（呼び方、デバイス名、使用習慣など）を"
                  "示した場合は、返答の最後に改行して <mem>xx</mem> と書いてください。xx には覚える具体的な内容を"
                  "入れてください。例：<mem>ユーザーはダークテーマを好みます</mem>。"
                  "覚えることがない場合はこのマーカーを書かないでください。"),
    }
    # 记忆注入段的小标题：跟记忆指令同语言，避免非中文请求里混入中文行
    _AI_MEMORY_HEADER = {
        "zh-CN": "以下是用户此前确认需要长期记住的偏好（越靠后越新）：\n",
        "en-US": "These are the long-term preferences the user has confirmed (newest last):\n",
        "ja-JP": "以下はユーザーが以前に確認した長期的に記憶すべき好みです（下ほど新しい）：\n",
    }
    # 状态文本标签：数值格式不变，只换文案（含时间/单位/括号与分隔符）
    _AI_LABELS = {
        "zh-CN": {
            "cpu": "CPU使用率: {:.1f}%", "memory": "内存使用率: {:.1f}%", "disk": "磁盘使用率: {:.1f}%",
            "hardware": "硬件: ", "mem_gb": "{}GB 内存", "nas": "NAS设备: ",
            "online": "在线", "offline": "离线",
            "nas_open": "{}（{}", "nas_close": "）", "nas_sep": "；",
            "nas_memory": ", 内存 {:.1f}%", "nas_disk": ", 磁盘 {:.1f}%", "nas_temp": ", 温度{:.1f}°C",
        },
        "en-US": {
            "cpu": "CPU usage: {:.1f}%", "memory": "Memory usage: {:.1f}%", "disk": "Disk usage: {:.1f}%",
            "hardware": "Hardware: ", "mem_gb": "{}GB RAM", "nas": "NAS devices: ",
            "online": "online", "offline": "offline",
            "nas_open": "{} ({}", "nas_close": ")", "nas_sep": "; ",
            "nas_memory": ", memory {:.1f}%", "nas_disk": ", disk {:.1f}%", "nas_temp": ", temp {:.1f}°C",
        },
        "ja-JP": {
            "cpu": "CPU 使用率: {:.1f}%", "memory": "メモリ使用率: {:.1f}%", "disk": "ディスク使用率: {:.1f}%",
            "hardware": "ハードウェア: ", "mem_gb": "{}GB メモリ", "nas": "NAS デバイス: ",
            "online": "オンライン", "offline": "オフライン",
            "nas_open": "{}（{}", "nas_close": "）", "nas_sep": "、",
            "nas_memory": "、メモリ {:.1f}%", "nas_disk": "、ディスク {:.1f}%", "nas_temp": "、温度{:.1f}°C",
        },
    }

    def _ai_text(table: dict, lang: str) -> str:
        """按 lang 二选一；未知语言（含缺省）回退中文。"""
        return table.get(lang) or table[_AI_LANG_FALLBACK]

    def _memory_enabled() -> bool:
        """记忆开关：读取失败按关闭处理（与原行为一致）。"""
        try:
            from core import ai_memory as _aim
            return bool(_aim.settings().get("enabled"))
        except Exception:
            return False

    def _system_static(lang: str = "zh-CN") -> str:
        """静态段：角色、使用规则、格式约束（记忆开启时含记忆指令）。

        同一 lang 与同一记忆开关下逐字节稳定，是 DeepSeek 前缀缓存的主要命中区间，
        因此本函数内不得出现任何随时间变化的内容。
        """
        text = _ai_text(_AI_HEADER, lang) + _ai_text(_AI_TRAILER, lang)
        text += "\n" + _ai_text(_AI_FORMAT_RULES, lang)
        if _memory_enabled():
            text += "\n" + _ai_text(_AI_MEMORY_INSTRUCTION, lang)
        return text

    def _system_dynamic(lang: str = "zh-CN") -> str:
        """动态段：本次请求的实时系统状态，整体后置，避免污染静态前缀。"""
        from core.system_state import system_state

        labels = _ai_text(_AI_LABELS, lang)

        snap = {}
        try:
            s = system_state.snapshot()
            if isinstance(s, dict):
                snap = s
        except Exception:
            pass

        lines = []
        mon = snap.get("monitor", {}) or {}
        lines.append(labels["cpu"].format(_num(mon.get("cpu"))))
        lines.append(labels["memory"].format(_num(mon.get("memory"))))
        lines.append(labels["disk"].format(_num(mon.get("disk"))))

        hw = snap.get("hardware", {}) or {}
        cpu_m = _clean_text((hw.get("cpu") or {}).get("model"), 60)
        gpu_m = _clean_text((hw.get("gpu") or {}).get("name"), 60)
        mem_gb = _num((hw.get("memory") or {}).get("total_gb"))
        hw_bits = []
        if cpu_m:
            hw_bits.append(cpu_m)
        if gpu_m:
            hw_bits.append(gpu_m)
        if mem_gb > 0:
            hw_bits.append(labels["mem_gb"].format(int(mem_gb)))
        if hw_bits:
            lines.append(labels["hardware"] + ", ".join(hw_bits))

        nas = snap.get("nas", {}) or {}
        if isinstance(nas, dict):
            nas_bits = []
            for name, dv in list(nas.items())[:4]:
                if not isinstance(dv, dict):
                    continue
                clean_name = _clean_text(name, 40)
                if not clean_name:
                    continue
                online_raw = dv.get("online")
                online = not (online_raw is False
                              or str(online_raw).strip().lower() in ("false", "0", "offline", "off"))
                bit = labels["nas_open"].format(clean_name, labels["online"] if online else labels["offline"])
                if online:
                    nm = dv.get("memory")
                    npct = nm.get("percent") if isinstance(nm, dict) else nm
                    nd = dv.get("disk")
                    dpct = nd.get("percent") if isinstance(nd, dict) else nd
                    bit += ", CPU {:.1f}%".format(_num(dv.get("cpu")))
                    bit += labels["nas_memory"].format(_num(npct))
                    bit += labels["nas_disk"].format(_num(dpct))
                    temp = _num(dv.get("temperature"), None)
                    if temp is not None:
                        bit += labels["nas_temp"].format(temp)
                nas_bits.append(bit + labels["nas_close"])
            if nas_bits:
                lines.append(labels["nas"] + labels["nas_sep"].join(nas_bits))

        if not lines:
            return _ai_text(_AI_HEADER_NO_DATA, lang)
        body = "\n".join(lines)
        if len(body) > 1000:
            body = body[:1000]
        return _ai_text(_AI_STATUS_LEAD, lang) + "\n" + body

    def _system_context(lang: str = "zh-CN") -> str:
        """兼容入口：静态段在前、动态段在后（供仍需要单串提示词的调用方）。"""
        return _system_static(lang) + "\n" + _system_dynamic(lang)

    # ── AI 流式对话 ──
    def _handle_ai_chat(messages, provider, request_id, lang="zh-CN"):
        """在独立线程中执行 AI 流式对话，通过 stdout 推送 token。

        lang：界面语言（zh-CN / en-US），决定 system 提示词、记忆标记与截断提示的语言。
        无状态设计：每次对话都由前端带上 lang，后端不记忆上次的语言，避免语言漂移。
        未知值或缺省（旧前端 / 旧 preload / 旧 backend 组合）一律回退中文。
        """
        # 只接受已知语言，其余回退默认（避免把任意字符串塞进提示词表查询）
        if lang not in _AI_HEADER:
            lang = _AI_LANG_FALLBACK
        def _run():
            from core.ai_client import chat_stream
            def _push_token(token, token_type="content"):
                msg = json.dumps({
                    "type": "ai_token",
                    "data": {"token": token, "kind": token_type},
                    "requestId": request_id,
                }, ensure_ascii=False)
                _safe_print(msg, flush=True)
            try:
                static_ctx = _system_static(lang)
                base_msgs = messages if isinstance(messages, list) else []
                # 历史消息清洗：只保留合法角色；字符串内容做同样的安全清理，避免脏字符回灌模型
                clean_msgs = []
                for m in base_msgs:
                    if not isinstance(m, dict):
                        continue
                    role = str(m.get("role", "")).strip()
                    if role not in ("system", "user", "assistant", "tool"):
                        continue
                    content = m.get("content")
                    if isinstance(content, str):
                        content = _clean_text(content, 4000)
                    clean_msgs.append({"role": role, "content": content})
                # 统一剔除前端遗留的 role=system 消息（系统提示改由 Python 侧下发）
                clean_msgs = [m for m in clean_msgs if m.get("role") != "system"]
                # 仅保留最近若干条历史，防止长对话上下文膨胀或脏数据回灌
                if len(clean_msgs) > _AI_MAX_HISTORY:
                    clean_msgs = clean_msgs[-_AI_MAX_HISTORY:]
                # 前缀缓存布局（顺序即缓存收益）：静态段（逐字节稳定）→ 记忆段（半静态，
                # 确定性排序）→ 动态系统状态（每次请求都会变）→ 对话历史。
                prefix_msgs = []
                if static_ctx:
                    prefix_msgs.append({"role": "system", "content": static_ctx})
                # 记忆开关开启时注入最近若干条长期记忆（独立 system 消息，不占用系统状态预算）
                try:
                    from core import ai_memory as _aim
                    if _aim.settings().get("enabled"):
                        _recent_mem = _aim.load_recent(_AI_MEMORY_LIMIT)
                        # 确定性排序：先 ts 再 id；同一份记忆每次注入的顺序完全一致
                        _recent_mem = sorted(_recent_mem, key=lambda it: (it.get("ts", ""), it.get("id", "")))
                        _mem_lines = []
                        for _item in _recent_mem:
                            _c = _clean_text(_item.get("content", ""), 200)
                            if _c:
                                _mem_lines.append("- " + _c)
                        if _mem_lines:
                            prefix_msgs.append({
                                "role": "system",
                                "content": _ai_text(_AI_MEMORY_HEADER, lang) + "\n".join(_mem_lines),
                            })
                except Exception:
                    pass
                # 动态系统状态整体后置：静态段与记忆段因此保持逐字节稳定
                dynamic_ctx = _system_dynamic(lang)
                if dynamic_ctx:
                    prefix_msgs.append({"role": "system", "content": dynamic_ctx})
                chat_msgs = prefix_msgs + clean_msgs
                result = chat_stream(chat_msgs, provider, on_token=_push_token, lang=lang)
                # 结构化错误：chat_stream 失败时返回 {"code": ..., "params": {...}}，此时正文为空
                ai_error = result if isinstance(result, dict) else None
                reply_text = "" if ai_error else result
                memory_saved = []
                try:
                    from core import ai_memory as _aim
                    _found = []
                    if ai_error is None:
                        reply_text, _found = _aim.extract_markers(result)
                    if _found and _aim.settings().get("enabled"):
                        for _item in _found:
                            # v1.6.0：给提取到的记忆补上 kind/tags/source，
                            # 让 1.5.0 铺设的结构化字段真正参与检索与过滤
                            try:
                                _meta = _aim.derive_metadata(_item)
                            except Exception:
                                _meta = {"kind": "fact", "tags": []}
                            _r = _aim.append(
                                _item,
                                kind=_meta.get("kind", "fact"),
                                tags=_meta.get("tags") or [],
                                source="chat",
                            )
                            # 库存已有相同内容（归一化比较）时跳过，不写入也不提示“已记住”
                            if _r and not _r.get("duplicate"):
                                memory_saved.append(_item)
                except Exception:
                    memory_saved = []
                # 发送完成信号
                done_msg = json.dumps({
                    "type": "ai_done",
                    "text": reply_text,
                    "memory": memory_saved,
                    "error": ai_error,
                    "requestId": request_id,
                }, ensure_ascii=False)
                _safe_print(done_msg, flush=True)
            except Exception as e:
                err_msg = json.dumps({
                    "type": "ai_done",
                    "text": "",
                    "memory": [],
                    "error": {"code": "ai.err.internal", "params": {"detail": str(e)}},
                    "requestId": request_id,
                }, ensure_ascii=False)
                _safe_print(err_msg, flush=True)
        threading.Thread(target=_run, daemon=True).start()

    # ── 配置管理 ──
    # ══════════════════════════════════════════════════════════════════
    # P0 安全边界（DL-SEC-02）：配置字段白名单、凭据脱敏、原子写入、
    # NAS 目标收口、SSH 主机密钥信任（S1/S2/S5/S8）
    # ══════════════════════════════════════════════════════════════════
    from core import net_policy as _net_policy
    from core import ssh_trust as _ssh_trust
    from core.config import _get_user_config_path
    import os
    import re as _re

    _FORBIDDEN_KEYS = {"__proto__", "constructor", "prototype"}
    _AI_PROVIDERS = {"ollama", "openai"}
    _LANG_VALUES = {"zh-CN", "en-US", "ja-JP"}

    # 渲染进程可读字段（凭据不在其中，凭据只返回 configured/mask）
    _CONFIG_READ_FIELDS = (
        "ai.provider",
        "ai.ollama.base_url", "ai.ollama.model",
        "ai.openai.base_url", "ai.openai.model",
        "ai.memory.enabled", "ai.memory.dir",
        "ai.history.enabled", "ai.history.limit",
        "ai.allow_insecure_http", "ai.ca_bundle",
        "monitor_interval", "monitor_alert_cooldown",
        "monitor_threshold_cpu", "monitor_threshold_memory", "monitor_threshold_disk",
        "nas_interval", "nas_mock_enabled",
    )
    # 渲染进程可写字段（api_key 仅 dirty 时写入；nas_devices 走 save_device）
    _CONFIG_WRITE_FIELDS = frozenset(_CONFIG_READ_FIELDS) | {"ai.openai.api_key"}

    def _err_resp(code, **params):
        return {"ok": False, "error": {"code": code, "params": params}}

    def _load_json_file(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _atomic_write_json(path, data):
        """原子写 JSON：同目录 tmp + fsync + os.replace。

        注意：原子替换不等于突然断电后的持久性保证（P1 迁移需分别测试
        进程崩溃、系统崩溃与断电），这里只保证不会出现半截文件。
        """
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def _reject_forbidden(value, depth=0):
        if depth > 8:
            raise ValueError("nesting too deep")
        if isinstance(value, dict):
            for key, sub in value.items():
                if not isinstance(key, str):
                    raise ValueError("non-string key")
                if key in _FORBIDDEN_KEYS:
                    raise ValueError("forbidden key: " + key)
                _reject_forbidden(sub, depth + 1)
        elif isinstance(value, list):
            for item in value:
                _reject_forbidden(item, depth + 1)

    def _mask_secret(value):
        text = value if isinstance(value, str) else ""
        if not text:
            return {"configured": False, "mask": ""}
        # BB-C1-01：密文也不返回尾部，避免把密文当敏感信息泄露。
        try:
            from core import secret_store as _ss
            if _ss.is_protected(text):
                return {"configured": True, "mask": "••••"}
        except Exception:
            pass
        if len(text) > 8:
            return {"configured": True, "mask": "…" + text[-4:]}
        return {"configured": True, "mask": "…"}

    def _public_device(device):
        if not isinstance(device, dict):
            return None
        out = {}
        for key in ("name", "host", "port", "username", "interval"):
            if key in device:
                out[key] = device[key]
        out["password_configured"] = bool(device.get("password"))
        return out

    def _raw_configs():
        # 以 dataclass 默认值为底，保证全新安装（无 config.json）时白名单字段也有默认值
        try:
            from dataclasses import asdict as _asdict
            merged = dict(_asdict(cfg))
        except Exception:
            merged = {}
        public_raw = _load_json_file(cfg.config_file)
        user = _load_json_file(_get_user_config_path())
        # 旧 config.json 的敏感块只保留在 raw 文件中用于迁移失败时的数据保全，
        # 绝不再进入 merged，也不提供给运行时的凭据解析。
        public_safe = dict(public_raw)
        try:
            from core.secret_store import SENSITIVE_KEYS as _SENSITIVE_KEYS
            for _k in _SENSITIVE_KEYS:
                public_safe.pop(_k, None)
        except Exception:
            pass
        merged.update(public_safe)
        merged.update(user)
        # 返回 raw public 供“保存非敏感配置”时不意外删除旧数据；merged 已隔离。
        return public_raw, user, merged

    def _flatten_patch(node, prefix=None, out=None):
        prefix = list(prefix or [])
        out = out if out is not None else {}
        if isinstance(node, dict):
            for key, sub in node.items():
                # W-01：扁平点号键会与嵌套键产生等价路径，必须拒绝而非猜测。
                if not isinstance(key, str) or not key or "." in key:
                    raise ValueError("ambiguousPath")
                _flatten_patch(sub, prefix + [key], out)
        else:
            if not prefix:
                raise ValueError("emptyPath")
            path = ".".join(prefix)
            if path in out:
                raise ValueError("duplicatePath")
            out[path] = node
        return out

    def _apply_path(doc, path, value):
        parts = path.split(".")
        cur = doc
        for part in parts[:-1]:
            nxt = cur.get(part)
            if not isinstance(nxt, dict):
                nxt = {}
                cur[part] = nxt
            cur = nxt
        cur[parts[-1]] = value

    def _validate_url_value(value):
        text = value.strip() if isinstance(value, str) else ""
        if not text:
            return None
        from urllib.parse import urlsplit
        try:
            parsed = urlsplit(text)
        except Exception:
            return "URL 解析失败"
        if (parsed.scheme or "").lower() not in ("http", "https"):
            return "仅允许 http/https"
        if parsed.username or parsed.password:
            return "URL 不允许包含账号信息"
        if not parsed.hostname:
            return "URL 缺少主机"
        return None

    def _validate_http_exception(entry):
        """HTTP 例外只允许私有/Tailscale 的 IP 字面量（可带端口）。"""
        text = entry.strip() if isinstance(entry, str) else ""
        if not text:
            return "为空"
        if "://" in text:
            return "不允许包含协议前缀"
        host, port = text, "80"
        if text.startswith("[") and "]" in text:
            host, _, rest = text[1:].partition("]")
            port = rest.lstrip(":") or "80"
        elif ":" in text:
            host, _, port = text.partition(":")
        import ipaddress
        try:
            ip = ipaddress.ip_address(host)
        except Exception:
            return "只允许 IP 字面量（域名禁止）"
        category = _net_policy.classify_ip(ip)
        if category not in ("private", "tailscale"):
            return "不允许该地址类别: " + category
        try:
            port_num = int(port)
        except Exception:
            return "端口非法"
        if port_num < 1 or port_num > 65535:
            return "端口非法"
        return None

    def _validate_value_for_path(path, value):
        """按白名单路径校验类型与取值范围；返回 None 表示通过。"""
        if path == "ai.provider":
            return None if value in _AI_PROVIDERS else "provider 取值非法"
        if path in ("ai.ollama.base_url", "ai.openai.base_url"):
            if not isinstance(value, str) or len(value) > 500:
                return "长度或类型非法"
            return _validate_url_value(value)
        if path in ("ai.ollama.model", "ai.openai.model"):
            return None if isinstance(value, str) and len(value) <= 200 else "长度或类型非法"
        if path in ("ai.memory.enabled", "ai.history.enabled", "nas_mock_enabled"):
            return None if isinstance(value, bool) else "必须是布尔值"
        if path == "ai.memory.dir":
            if not isinstance(value, str) or len(value) > 500:
                return "长度或类型非法"
            from core import path_policy as _pp
            _norm, _err = _pp.validate_local_dir(value)
            return _err
        if path == "ai.history.limit":
            return None if isinstance(value, int) and not isinstance(value, bool) and 20 <= value <= 5000 else "范围 20-5000"
        if path == "ai.ca_bundle":
            if not isinstance(value, str) or len(value) > 500:
                return "长度或类型非法"
            if not value.strip():
                return None
            from core import path_policy as _pp
            _norm, _err = _pp.validate_local_file(value)
            return _err
        if path == "ai.allow_insecure_http":
            if not isinstance(value, list) or len(value) > 16:
                return "必须是长度不超过 16 的数组"
            for entry in value:
                problem = _validate_http_exception(entry)
                if problem:
                    return problem
            return None
        if path in ("monitor_threshold_cpu", "monitor_threshold_memory", "monitor_threshold_disk"):
            return None if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 100 else "范围 1-100"
        if path == "monitor_interval":
            return None if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 3600 else "范围 1-3600"
        if path == "monitor_alert_cooldown":
            return None if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 86400 else "范围 0-86400"
        if path == "nas_interval":
            return None if isinstance(value, int) and not isinstance(value, bool) and 5 <= value <= 3600 else "范围 5-3600"
        return "未知字段"

    def _get_config_data():
        """返回渲染进程可读的配置：字段白名单 + 凭据仅状态。

        真实 API Key / NAS 密码永远不会出现在返回值里（DL-SEC-02 / S2）。
        """
        public, user, merged = _raw_configs()
        out = {}

        def _pick(path):
            cur = merged
            for part in path.split("."):
                if not isinstance(cur, dict) or part not in cur:
                    return (False, None)
                cur = cur[part]
            return (True, cur)

        for path in _CONFIG_READ_FIELDS:
            ok, value = _pick(path)
            if ok:
                _apply_path(out, path, value)
        out.setdefault("ai", {})
        _ok, api_key = _pick("ai.openai.api_key")
        out["ai"].setdefault("openai", {})["api_key"] = _mask_secret(api_key)
        _ok, token = _pick("auth_token")
        out["auth_token"] = _mask_secret(token)
        devices = merged.get("nas_devices")
        out["nas_devices"] = [item for item in
                              (_public_device(x) for x in (devices if isinstance(devices, list) else []))
                              if item]
        try:
            from core import secret_store as _ss
            out["credential_health"] = _ss.credential_health()
        except Exception:
            out["credential_health"] = None
        out["ok"] = True
        return out

    def _save_config_patch(patch, dirty=None):
        """白名单字段的增量保存：未知字段拒绝、空值不覆盖、敏感字段仅 dirty 时写入。"""
        if not isinstance(patch, dict):
            return _err_resp("cfg.err.invalidPatch")
        dirty = [d for d in (dirty or []) if isinstance(d, str)]
        try:
            _reject_forbidden(patch)
        except ValueError as e:
            return _err_resp("cfg.err.invalidField", detail=str(e)[:80])
        try:
            flat = _flatten_patch(patch)
        except Exception:
            return _err_resp("cfg.err.invalidField", detail="flattenFailed")
        public, user, _merged = _raw_configs()
        changed = False
        old_memory_dir = ""
        try:
            old_memory_dir = ((user.get("ai") or {}).get("memory") or {}).get("dir") or ""
        except Exception:
            old_memory_dir = ""

        def _effective_memory_dir(raw):
            """W-02-R1：解析旧/新记忆目录；旧值不合法时不访问它。"""
            from core import path_policy as _pp
            from core.config import BASE_DATA_DIR
            if isinstance(raw, str) and raw.strip():
                norm, err = _pp.validate_local_dir(raw)
                return norm, err
            default = os.path.join(BASE_DATA_DIR, "memory")
            norm, err = _pp.validate_local_dir(default)
            return norm, err

        old_effective_memory, old_memory_error = _effective_memory_dir(old_memory_dir)
        for path, value in flat.items():
            if path == "nas_devices":
                return _err_resp("cfg.err.invalidField", detail="nas_devices 使用 save_device")
            if path not in _CONFIG_WRITE_FIELDS:
                return _err_resp("cfg.err.unknownField", field=path[:80])
            if path == "ai.openai.api_key":
                if path not in dirty:
                    continue  # 未修改或空值：不覆盖旧凭据
                if not isinstance(value, str):
                    return _err_resp("cfg.err.invalidType", field=path)
                text = value.strip()
                if not text:
                    continue  # 空值不覆盖；清除必须走 clear_credential
                from core import secret_store as _ss
                _token = _ss.protect(text[:200])
                if not _token:
                    return _err_resp("cfg.err.secretStorageUnavailable")
                _apply_path(user, path, _token)
                changed = True
                continue
            problem = _validate_value_for_path(path, value)
            if problem:
                return _err_resp("cfg.err.invalidValue", field=path, detail=str(problem)[:80])
            # W-02：保存时必须写回规范化后的可信路径，而不是 renderer 原文。
            if path in ("ai.memory.dir", "ai.ca_bundle") and isinstance(value, str):
                from core import path_policy as _pp
                if value.strip():
                    _nv, _ne = (_pp.validate_local_dir(value) if path == "ai.memory.dir"
                                else _pp.validate_local_file(value))
                    if _ne:
                        return _err_resp("cfg.err.invalidValue", field=path, detail=_ne)
                    value = _nv
                else:
                    value = ""
            if path.startswith("ai."):
                _apply_path(user, path, value)
            else:
                _apply_path(public, path, value)
            changed = True
        if not changed:
            return {"ok": True, "changed": False}
        # 记忆目录变更迁移。旧配置路径只有在通过当前路径策略后才可访问；
        # 复制失败时先不写配置，保留旧路径和旧数据，避免把用户指针切到空目录。
        try:
            new_memory_dir = ((user.get("ai") or {}).get("memory") or {}).get("dir") or ""
            new_effective_memory, new_memory_error = _effective_memory_dir(new_memory_dir)
            if new_memory_error:
                return _err_resp("cfg.err.invalidValue", field="ai.memory.dir", detail=new_memory_error)
            if not old_memory_error and os.path.normcase(old_effective_memory) != os.path.normcase(new_effective_memory):
                from core import ai_memory as _aim
                migrated = _aim.migrate(old_effective_memory, new_effective_memory)
                if not migrated.get("ok"):
                    return _err_resp("cfg.err.memoryMigrationFailed")
            # old_memory_error：旧路径不安全，不访问也不迁移；用户可安全切换到新目标。
        except Exception:
            return _err_resp("cfg.err.memoryMigrationFailed")
        try:
            _atomic_write_json(cfg.config_file, public)
            _atomic_write_json(_get_user_config_path(), user)
            from core import secret_store as _ss
            _ss.invalidate_credentials_cache()
        except Exception as e:
            return _err_resp("cfg.err.writeFailed", detail=str(e)[:120])
        return {"ok": True, "changed": True}

    def _validate_device(device):
        if not isinstance(device, dict):
            return "device 必须是对象"
        try:
            _reject_forbidden(device)
        except ValueError as e:
            return str(e)[:80]
        allowed = {"name", "host", "port", "username", "interval", "password"}
        for key in device.keys():
            if key not in allowed:
                return "未知设备字段: " + str(key)[:40]
        name = device.get("name")
        if not isinstance(name, str) or not name.strip() or len(name) > 64:
            return "name 必须为 1-64 字符"
        host = device.get("host")
        if not isinstance(host, str) or not host.strip() or len(host) > 255:
            return "host 必须为 1-255 字符"
        port = device.get("port", 22)
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            return "port 范围 1-65535"
        username = device.get("username", "")
        if not isinstance(username, str) or len(username) > 128:
            return "username 长度非法"
        interval = device.get("interval", 15)
        if not isinstance(interval, int) or isinstance(interval, bool) or not 5 <= interval <= 3600:
            return "interval 范围 5-3600"
        password = device.get("password", "")
        if not isinstance(password, str) or len(password) > 256:
            return "password 长度非法"
        return None

    def _save_device(device, dirty=None):
        """新增或更新 NAS 设备；password 仅在 dirty 且非空时写入，空值不覆盖。"""
        problem = _validate_device(device)
        if problem:
            return _err_resp("cfg.err.invalidValue", detail=problem)
        dirty = [d for d in (dirty or []) if isinstance(d, str)]
        _public, user, _merged = _raw_configs()
        devices = user.get("nas_devices")
        if not isinstance(devices, list):
            devices = []
        name = device.get("name").strip()
        existing = next((d for d in devices if isinstance(d, dict) and d.get("name") == name), None)
        fields = {k: v for k, v in device.items() if k in ("name", "host", "port", "username", "interval")}
        if existing is None:
            existing = {}
            devices.append(existing)
        existing.update(fields)
        password = device.get("password")
        if "password" in dirty and isinstance(password, str) and password:
            from core import secret_store as _ss
            _token = _ss.protect(password)
            if not _token:
                return _err_resp("cfg.err.secretStorageUnavailable")
            existing["password"] = _token
        user["nas_devices"] = devices
        try:
            _atomic_write_json(_get_user_config_path(), user)
            from core import secret_store as _ss
            _ss.invalidate_credentials_cache()
        except Exception as e:
            return _err_resp("cfg.err.writeFailed", detail=str(e)[:120])
        return {"ok": True, "device": _public_device(existing)}

    def _delete_device(name):
        if not isinstance(name, str) or not name.strip() or len(name) > 64:
            return _err_resp("cfg.err.invalidValue", detail="name 非法")
        _public, user, _merged = _raw_configs()
        devices = user.get("nas_devices")
        kept = [d for d in (devices if isinstance(devices, list) else [])
                if not (isinstance(d, dict) and d.get("name") == name.strip())]
        user["nas_devices"] = kept
        try:
            _atomic_write_json(_get_user_config_path(), user)
            from core import secret_store as _ss
            _ss.invalidate_credentials_cache()
        except Exception as e:
            return _err_resp("cfg.err.writeFailed", detail=str(e)[:120])
        return {"ok": True}

    def _clear_credential(kind, name=None):
        """显式清除凭据（空值不删除，删除必须调用本接口）。"""
        _public, user, _merged = _raw_configs()
        if kind == "ai_key":
            ai = user.get("ai") if isinstance(user.get("ai"), dict) else {}
            openai = ai.get("openai") if isinstance(ai.get("openai"), dict) else {}
            openai.pop("api_key", None)
        elif kind == "auth_token":
            user.pop("auth_token", None)
        elif kind == "nas_password":
            if not isinstance(name, str) or not name.strip():
                return _err_resp("cfg.err.invalidValue", detail="name 必填")
            found = False
            for item in user.get("nas_devices") or []:
                if isinstance(item, dict) and item.get("name") == name.strip():
                    item.pop("password", None)
                    found = True
            if not found:
                return _err_resp("cfg.err.invalidValue", detail="设备不存在")
        else:
            return _err_resp("cfg.err.invalidValue", detail="未知凭据类型")
        try:
            _atomic_write_json(_get_user_config_path(), user)
            from core import secret_store as _ss
            _ss.invalidate_credentials_cache()
        except Exception as e:
            return _err_resp("cfg.err.writeFailed", detail=str(e)[:120])
        return {"ok": True}

    def _get_nas_devices():
        """内部使用：只从用户凭据配置读取并严格解密 NAS 凭据。

        BB-C1-01-R1：旧 config.json 不再作为 NAS 凭据来源。
        BB-C1-01-R2：NAS 设备按设备独立校验，不能因为无关的 AI/auth_token
        凭据损坏而把全部设备清空。无效密码仍然失败关闭，不回退明文。
        """
        from core import secret_store as _ss
        return _ss.load_nas_devices()

    def _resolve_device(device_id):
        """按设备名解析已保存设备；未知设备返回 None（S5：不接受任意 host/port）。"""
        name = device_id.strip() if isinstance(device_id, str) else ""
        if not name:
            return None
        for device in _get_nas_devices():
            if isinstance(device, dict) and device.get("name") == name:
                return device
        return None

    def _nas_connection_test(device_id):
        """连通性测试：只接受已保存设备名；先校验主机身份，未信任不发凭据。"""
        from core import secret_store as _ss
        device = _resolve_device(device_id)
        if device is None:
            state = _ss.nas_device_credential_state(device_id)
            code = "ssh.err.credentialUnavailable" if state == "unusable" else "ssh.err.deviceNotConfigured"
            return _err_resp(code, device=str(device_id)[:64])
        host = device.get("host", "")
        try:
            port = int(device.get("port") or 22)
        except Exception:
            port = 22
        try:
            client = _ssh_trust.connect_ssh(
                host, port, device.get("username", ""), device.get("password", ""),
                timeout=5, banner_timeout=5, auth_timeout=5,
            )
            client.close()
            return {"ok": True}
        except _ssh_trust.UntrustedHost as e:
            return _err_resp(e.code, host=host, port=port, fingerprint=e.params.get("fingerprint", ""))
        except _ssh_trust.HostKeyChanged as e:
            return _err_resp(e.code, host=host, port=port,
                             old_fingerprint=e.params.get("old_fingerprint", ""),
                             new_fingerprint=e.params.get("new_fingerprint", ""))
        except Exception as e:
            return _err_resp("net.connectFailed", detail=_ssh_trust_sanitize(e))

    def _ssh_trust_sanitize(err):
        text = str(err)
        text = _re.sub(r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s'\")]+", "<url>", text)
        return text[:160]

    def _test_nas_connection(device_id, request_id=None, async_mode=False):
        if not async_mode:
            return _nas_connection_test(device_id)
        return _io_submit("test_nas_connection", request_id,
                          lambda: _nas_connection_test(device_id), "nas_test_result")

    def _ssh_probe(device_id):
        from core import secret_store as _ss
        device = _resolve_device(device_id)
        if device is None:
            state = _ss.nas_device_credential_state(device_id)
            code = "ssh.err.credentialUnavailable" if state == "unusable" else "ssh.err.deviceNotConfigured"
            return _err_resp(code, device=str(device_id)[:64])
        host = device.get("host", "")
        try:
            port = int(device.get("port") or 22)
        except Exception:
            port = 22
        try:
            info = _ssh_trust.probe_host_key(host, port, timeout=5)
        except Exception as e:
            return _err_resp("net.connectFailed", detail=_ssh_trust_sanitize(e))
        record = _ssh_trust.get_record(host, port)
        return {
            "ok": True,
            "identity": info["identity"],
            "host": host,
            "port": port,
            "key_type": info["key_type"],
            "fingerprint": info["fingerprint"],
            "trusted": bool(record),
            "trusted_fingerprint": (record or {}).get("fingerprint", ""),
        }

    def _ssh_confirm_trust(device_id, fingerprint, replace=False):
        from core import secret_store as _ss
        device = _resolve_device(device_id)
        if device is None:
            state = _ss.nas_device_credential_state(device_id)
            code = "ssh.err.credentialUnavailable" if state == "unusable" else "ssh.err.deviceNotConfigured"
            return _err_resp(code, device=str(device_id)[:64])
        host = device.get("host", "")
        try:
            port = int(device.get("port") or 22)
        except Exception:
            port = 22
        if not isinstance(fingerprint, str) or not fingerprint.strip():
            return _err_resp("ssh.err.fingerprintMismatch", reason="empty")
        try:
            if replace:
                record = _ssh_trust.re_trust(host, port, fingerprint.strip())
            else:
                record = _ssh_trust.confirm_trust(host, port, fingerprint.strip())
        except _ssh_trust.FingerprintMismatch as e:
            return _err_resp(e.code, observed=str(e.params.get("observed", ""))[:128])
        except Exception as e:
            return _err_resp("ssh.err.trustStoreUnavailable", detail=_ssh_trust_sanitize(e))
        return {"ok": True, "record": record}


    # ── 渲染进程命令白名单与参数校验（P0 / S3）──
    # 来源不来自渲染进程输入：只有 stdin（渲染进程经 Electron 主进程映射）进入本入口，
    # 内部业务逻辑直接调用函数，不经过这里，因此不存在 source=internal 提权路径。
    _RENDERER_COMMANDS = frozenset({
        "ping", "get_hardware", "get_config",
        "save_config_patch", "save_device", "delete_device", "clear_credential",
        "reload_config", "ai_chat",
        "get_ai_memory", "delete_ai_memory", "clear_ai_memory", "dedupe_ai_memory",
        "chat_history_get", "chat_history_append", "chat_history_clear",
        "test_nas_connection", "ssh_probe", "ssh_confirm_trust",
        "terminal_input", "terminal_resize", "terminal_close", "terminal_attach",
        "ssh_terminal_init",
    })
    _NO_PARAM_COMMANDS = frozenset({
        "ping", "get_hardware", "get_config", "reload_config",
        "get_ai_memory", "clear_ai_memory", "dedupe_ai_memory",
    })

    def _require_str(cmd, key, max_len=128, required=False):
        value = cmd.get(key)
        if value is None or value == "":
            if required:
                raise ValueError(key)
            return ""
        if not isinstance(value, str) or len(value) > max_len:
            raise ValueError(key)
        return value

    def _require_int(cmd, key, low, high):
        value = cmd.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(key)
        return value

    def _require_dirty(cmd):
        dirty = cmd.get("dirty")
        if dirty is None:
            return []
        if not isinstance(dirty, list) or len(dirty) > 32:
            raise ValueError("dirty")
        for item in dirty:
            if not isinstance(item, str) or len(item) > 128:
                raise ValueError("dirty")
        return dirty

    def _validate_command(cmd, ctype):
        if ctype in _NO_PARAM_COMMANDS:
            return
        if ctype == "ai_chat":
            messages = cmd.get("messages")
            if not isinstance(messages, list) or not 1 <= len(messages) <= 16:
                raise ValueError("messages")
            for msg in messages:
                if not isinstance(msg, dict):
                    raise ValueError("messages")
                if msg.get("role") not in ("user", "assistant"):
                    raise ValueError("messages.role")
                content = msg.get("content")
                if not isinstance(content, str) or len(content) > 4000:
                    raise ValueError("messages.content")
            if cmd.get("provider", "ollama") not in _AI_PROVIDERS:
                raise ValueError("provider")
            if cmd.get("lang", "zh-CN") not in _LANG_VALUES:
                raise ValueError("lang")
        elif ctype == "save_config_patch":
            if not isinstance(cmd.get("patch"), dict):
                raise ValueError("patch")
            _require_dirty(cmd)
        elif ctype == "save_device":
            if not isinstance(cmd.get("device"), dict):
                raise ValueError("device")
            _require_dirty(cmd)
        elif ctype == "delete_device":
            _require_str(cmd, "name", 64, required=True)
        elif ctype == "clear_credential":
            if cmd.get("kind") not in ("ai_key", "nas_password", "auth_token"):
                raise ValueError("kind")
            if cmd.get("kind") == "nas_password":
                _require_str(cmd, "name", 64, required=True)
        elif ctype == "delete_ai_memory":
            _require_int(cmd, "index", 0, 100000)
            _require_str(cmd, "expected_sha256", 64, required=True)
        elif ctype == "chat_history_get":
            if "limit" in cmd:
                _require_int(cmd, "limit", 1, 5000)
            _require_str(cmd, "session_id", 64)
        elif ctype == "chat_history_append":
            if cmd.get("role") not in ("user", "assistant"):
                raise ValueError("role")
            _require_str(cmd, "content", 12000, required=True)
            _require_str(cmd, "session_id", 64)
        elif ctype == "chat_history_clear":
            _require_str(cmd, "session_id", 64)
        elif ctype in ("terminal_close", "terminal_attach"):
            _require_str(cmd, "session_id", 64, required=True)
        elif ctype == "terminal_input":
            _require_str(cmd, "session_id", 64, required=True)
            data = cmd.get("data")
            if not isinstance(data, str) or len(data) > 8192:
                raise ValueError("data")
        elif ctype == "terminal_resize":
            _require_str(cmd, "session_id", 64, required=True)
            _require_int(cmd, "cols", 1, 500)
            _require_int(cmd, "rows", 1, 500)
        elif ctype == "ssh_terminal_init":
            _require_str(cmd, "device_id", 64, required=True)
            _require_int(cmd, "cols", 1, 500)
            _require_int(cmd, "rows", 1, 500)
        elif ctype == "test_nas_connection":
            _require_str(cmd, "device_id", 64, required=True)
        elif ctype == "ssh_probe":
            _require_str(cmd, "device_id", 64, required=True)
        elif ctype == "ssh_confirm_trust":
            _require_str(cmd, "device_id", 64, required=True)
            _require_str(cmd, "fingerprint", 128, required=True)
        else:
            raise ValueError("unknown")

    def _handle_command(cmd):
        """渲染进程入口：白名单命令 + 参数校验（S3）；未知命令与非法参数一律拒绝。"""
        if not isinstance(cmd, dict):
            return json.dumps({"error": "invalid command", "__cmd_response__": True},
                              ensure_ascii=False)
        request_id = cmd.get("requestId")
        ctype = cmd.get("cmd", "")
        if ctype not in _RENDERER_COMMANDS:
            resp = _err_resp("ipc.err.forbidden", command=str(ctype)[:64])
            resp["__cmd_response__"] = True
            if request_id:
                resp["requestId"] = request_id
            return json.dumps(resp, ensure_ascii=False)
        try:
            _validate_command(cmd, ctype)
        except ValueError:
            resp = _err_resp("ipc.err.invalidParams", detail="参数校验失败")
            resp["__cmd_response__"] = True
            if request_id:
                resp["requestId"] = request_id
            return json.dumps(resp, ensure_ascii=False)
        resp = None

        try:
            if ctype == "save_config_patch":
                resp = _save_config_patch(cmd.get("patch"), cmd.get("dirty"))
            elif ctype == "save_device":
                resp = _save_device(cmd.get("device"), cmd.get("dirty"))
            elif ctype == "delete_device":
                resp = _delete_device(cmd.get("name"))
            elif ctype == "clear_credential":
                resp = _clear_credential(cmd.get("kind"), cmd.get("name"))
            elif ctype == "ssh_probe":
                resp = _ssh_probe(cmd.get("device_id"))
            elif ctype == "ssh_confirm_trust":
                resp = _ssh_confirm_trust(cmd.get("device_id"), cmd.get("fingerprint"),
                                          bool(cmd.get("replace")))
            elif ctype == "get_hardware":
                payload = _format_state()
                resp = {"hardware": payload.get("hardware")}
            elif ctype == "ai_chat":
                # 流式 AI 对话：在独立线程中处理，通过 stdout 推送 token
                messages = cmd.get("messages", [])
                provider = cmd.get("provider", "ollama")
                req_id = cmd.get("requestId", "")
                # 界面语言随请求下发（缺省中文，旧前端不带该字段）
                _handle_ai_chat(messages, provider, req_id, cmd.get("lang", _AI_LANG_FALLBACK))
                resp = {"ok": True, "streaming": True}
            elif ctype == "get_ai_memory":
                from core import ai_memory as _aim
                _st = _aim.settings()
                _items = _aim.list_all()
                resp = {
                    "enabled": bool(_st.get("enabled")),
                    "dir": _st.get("dir", ""),
                    "count": len(_items),
                    "items": [
                        {"index": _i, "ts": _it.get("ts", ""), "content": _it.get("content", "")}
                        for _i, _it in enumerate(_items)
                    ],
                }
            elif ctype == "delete_ai_memory":
                from core import ai_memory as _aim
                try:
                    _idx = int(cmd.get("index"))
                except Exception:
                    _idx = -1
                _expected = str(cmd.get("expected_sha256") or "")
                _items = _aim.list_all()
                _digest_ok = False
                if 0 <= _idx < len(_items):
                    _it = _items[_idx]
                    _raw = str(_it.get("ts", "")) + "\0" + str(_it.get("content", ""))
                    _digest_ok = hashlib.sha256(_raw.encode("utf-8")).hexdigest() == _expected
                if _digest_ok:
                    # 锁内重新读取、比较摘要并原子写回，避免摘要核验与删除之间的竞态。
                    _deleted = _aim.delete(_idx, _expected)
                    resp = {"ok": True} if _deleted else {
                        "ok": False,
                        "error": {"code": "memory.err.staleTarget"},
                    }
                else:
                    resp = {"ok": False, "error": {"code": "memory.err.staleTarget"}}
            elif ctype == "clear_ai_memory":
                from core import ai_memory as _aim
                resp = {"ok": _aim.clear()}
            elif ctype == "dedupe_ai_memory":
                # 合并重复记忆（同一去重键保留最早一条），返回 {ok,total,kept,removed,message}
                from core import ai_memory as _aim
                resp = _aim.dedupe()
            elif ctype == "chat_history_get":
                from core import chat_store as _chat
                _st = _chat.settings()
                _limit = cmd.get("limit")
                _items = _chat.load(_limit if _limit else _st.get("limit"), cmd.get("session_id"))
                resp = {
                    "enabled": bool(_st.get("enabled")),
                    "dir": _st.get("dir", ""),
                    "limit": _st.get("limit", 0),
                    "count": len(_items),
                    "items": [
                        {
                            "index": _it.get("index", _i),
                            "id": _it.get("id", ""),
                            "ts": _it.get("ts", ""),
                            "role": _it.get("role", ""),
                            "content": _it.get("content", ""),
                            "session_id": _it.get("session_id", ""),
                        }
                        for _i, _it in enumerate(_items)
                    ],
                }
            elif ctype == "chat_history_append":
                from core import chat_store as _chat
                _entry = _chat.append(cmd.get("role"), cmd.get("content", ""),
                                      cmd.get("session_id"), cmd.get("ts"))
                resp = {"ok": bool(_entry), "entry": _entry or None,
                        "count": _chat.count(cmd.get("session_id"))}
            elif ctype == "chat_history_clear":
                from core import chat_store as _chat
                resp = {"ok": _chat.clear(cmd.get("session_id")),
                        "count": _chat.count(cmd.get("session_id"))}
            elif ctype == "ping":
                resp = {"pong": True}
            elif ctype == "get_config":
                resp = _get_config_data()
            elif ctype == "test_nas_connection":
                resp = _test_nas_connection(cmd.get("device_id"), request_id, bool(cmd.get("async")))
            elif ctype == "reload_config":
                # 重载配置：逐步独立 try-except，单步失败不阻塞后续
                reload_errors = []
                # 1. 停止所有 NAS 监控线程
                try:
                    stop_nas_monitor()
                except Exception as _e:
                    reload_errors.append("stop_nas: " + str(_e))
                # 2. 清理已删除设备的残留状态
                try:
                    from core import secret_store as _ss
                    _ss.invalidate_credentials_cache()
                    devices = _get_nas_devices()
                    device_names = {d.get("name", "") for d in devices if d.get("name")}
                    nas_state = system_state.get("nas", {})
                    for name in list(nas_state.keys()):
                        if name not in device_names:
                            system_state.delete("nas", name)
                except Exception as _e:
                    reload_errors.append("cleanup: " + str(_e))
                # 3. 重新加载配置
                try:
                    cfg.reload()
                except Exception as _e:
                    reload_errors.append("reload: " + str(_e))
                # 4. 重启 NAS 监控
                try:
                    start_nas_monitor()
                except Exception as _e:
                    reload_errors.append("start_nas: " + str(_e))

                if reload_errors:
                    resp = {"ok": True, "message": {"code": "cfg.reloadedWithErrors", "params": {}}, "warnings": reload_errors}
                else:
                    resp = {"ok": True, "message": {"code": "cfg.reloaded", "params": {}}}
            elif ctype == "terminal_input":
                # P0（S3）：sessionId 必须指向本进程管理的真实会话，伪造 id 不产生任何写入
                if cmd.get("session_id") not in _terminal_sessions:
                    resp = _err_resp("term.err.sessionGone", session_id=str(cmd.get("session_id", ""))[:64])
                else:
                    _handle_terminal_input(cmd.get("session_id"), cmd.get("data", ""))
                    resp = {"ok": True}
            elif ctype == "terminal_resize":
                if cmd.get("session_id") not in _terminal_sessions:
                    resp = _err_resp("term.err.sessionGone", session_id=str(cmd.get("session_id", ""))[:64])
                else:
                    _handle_terminal_resize(cmd.get("session_id"), cmd.get("cols", 80), cmd.get("rows", 24))
                    resp = {"ok": True}
            elif ctype == "terminal_close":
                _handle_terminal_close(cmd.get("session_id"))
                resp = {"ok": True}
            elif ctype == "terminal_attach":
                resp = _handle_terminal_attach(cmd.get("session_id"))
            elif ctype == "ssh_terminal_init":
                resp = _handle_ssh_terminal_init(
                    cmd.get("device_id", ""), 0,
                    cmd.get("cols", 80), cmd.get("rows", 24),
                    request_id, bool(cmd.get("async")),
                )
            else:
                resp = {"error": "unknown command"}
        except Exception as _e:
            # 顶层兜底：任何未捕获异常都返回 error 响应，绝不抛出
            resp = {"error": "handler error: " + str(_e)}

        if resp is None:
            resp = {"error": "handler returned None"}
        resp["__cmd_response__"] = True
        if request_id:
            resp["requestId"] = request_id
        return json.dumps(resp, ensure_ascii=False)

    def _get_history(hours):
        from core.monitor import query_history
        try:
            history = query_history(hours * 3600)
            if not history:
                return {"error": "no data"}
            if "error" in history:
                return {"error": history["error"], "count": history.get("count", 0)}
            return {
                "cpu_avg": history.get("cpu_avg", 0),
                "cpu_max": history.get("cpu_max", 0),
                "memory_avg": history.get("memory_avg", 0),
                "memory_max": history.get("memory_max", 0),
                "disk_avg": history.get("disk_avg", 0),
                "disk_max": history.get("disk_max", 0),
                "count": history.get("count", 0),
            }
        except Exception as e:
            return {"error": str(e)}

    def _stdin_reader():
        for line in sys.stdin:
            try:
                line = line.strip()
                if not line:
                    continue
                try:
                    cmd = json.loads(line)
                except json.JSONDecodeError:
                    _safe_print(json.dumps({"error": "invalid JSON"}), flush=True)
                    continue
                resp = _handle_command(cmd)
                _safe_print(resp, flush=True)
            except Exception as _e:
                # 任何异常都不能杀死 stdin 读取线程，否则后续命令全部无响应
                try:
                    err_resp = json.dumps({
                        "error": "command processing error: " + str(_e),
                        "__cmd_response__": True,
                    }, ensure_ascii=False)
                    _safe_print(err_resp, flush=True)
                except Exception:
                    pass

    # 启动 stdin 监听线程
    stdin_thread = threading.Thread(target=_stdin_reader, daemon=True)
    stdin_thread.start()

    # 主循环：每秒推送状态（1.5.1：帧内容与上一帧完全相同则跳过，另每 5 秒保底一帧做心跳）
    running = True
    _last_frame = None
    _last_frame_ts = 0.0
    _HEARTBEAT_SECONDS = 5.0
    while running:
        try:
            frame = json.dumps(_format_state(), ensure_ascii=False)
            now = time.time()
            if frame != _last_frame or (now - _last_frame_ts) >= _HEARTBEAT_SECONDS:
                _safe_print(frame, flush=True)
                _last_frame = frame
                _last_frame_ts = now
            time.sleep(1)
        except (BrokenPipeError, IOError):
            running = False
        except KeyboardInterrupt:
            running = False
        except Exception:
            time.sleep(1)


def cmd_system_state(args=None):
    from core.system_state import system_state
    from core.renderer import (
        render_cli, render_cli_hardware, render_cli_snapshot, render_cli_logs,
    )

    sub = getattr(args, "subcommand", None)
    snap = system_state.snapshot()

    if sub == "monitor":
        _safe_print(render_cli(snap))

    elif sub == "hardware":
        _safe_print(render_cli_hardware(snap))

    elif sub == "snapshot":
        _safe_print(render_cli_snapshot(snap))

    elif sub == "logs":
        _safe_print(render_cli_logs(snap))

    else:
        _safe_print("")
        _safe_print("=" * 56)
        _safe_print("  system_state (全部命名空间)")
        _safe_print("-" * 56)
        for ns_name in sorted(snap.keys()):
            ns = snap[ns_name]
            if isinstance(ns, dict):
                top_keys = list(ns.keys())[:6]
                _safe_print("  [{}]  {} keys: {}".format(
                    ns_name, len(ns), ", ".join(str(k) for k in top_keys)))
            else:
                _safe_print("  [{}]  type={}".format(ns_name, type(ns).__name__))
        _safe_print("=" * 56)
        _safe_print("")
        _safe_print("  子命令: dl state monitor | hardware | snapshot | logs")
        _safe_print("")


def cmd_hardware_refresh(args=None):
    from core.hardware import collect_all, invalidate_cache
    from core.system_state import system_state
    _safe_print("正在采集硬件信息...")
    invalidate_cache()
    data = collect_all(use_cache=False)
    _safe_print("[OK] 硬件信息已更新到 system_state[\"hardware\"]")
    cpu = data.get("cpu") or {}
    mem = data.get("memory") or {}
    _safe_print("  CPU: {}".format(cpu.get("model", "-")[:60]))
    _safe_print("  Memory: {:.1f} GB".format(mem.get("total_gb", 0)))
    _safe_print("  类型: {}".format(data.get("_device_type", "-")))


# ============================================================
#  交互式终端（State-Driven Command Prompt）
# ============================================================

_STATE_PROMPT = """  DigitalLab > 输入命令 (help / state / monitor / snapshot / hardware / init / ...)
"""


def _state_repl():
    import json

    _cli_header()
    _safe_print("")
    _safe_print("  State-Driven Command System — 输入 help 查看命令")
    _safe_print("  state = 查看系统状态 | monitor = 查看监控 | snapshot = 快照管理")
    _safe_print("-" * 56)

    while True:
        choice = _safe_input(_STATE_PROMPT).strip().lower()
        if not choice:
            continue
        if choice in ("0", "q", "quit", "exit"):
            break

        _safe_print("")

        # ── state queries (READ from system_state) ──
        if choice == "state" or choice == "system":
            cmd_system_state()

        elif choice == "state monitor" or choice == "monitor":
            from core.system_state import system_state
            from core.renderer import render_cli
            _safe_print(render_cli(system_state.snapshot()))

        elif choice == "state hardware" or choice == "hardware":
            cmd_system_state(types.SimpleNamespace(subcommand="hardware"))

        elif choice == "state snapshot" or choice.startswith("snapshot"):
            parts = choice.split()
            if len(parts) >= 2 and parts[1] == "list":
                cmd_system_state(types.SimpleNamespace(subcommand="snapshot"))
                cmd_snapshot(types.SimpleNamespace(subcommand="list", note="", snap_id1=None, snap_id2=None))
            elif len(parts) >= 2 and parts[1] == "create":
                cmd_snapshot()
            else:
                cmd_system_state(types.SimpleNamespace(subcommand="snapshot"))

        elif choice == "state logs" or choice == "logs":
            cmd_system_state(types.SimpleNamespace(subcommand="logs"))

        # ── write operations ──
        elif choice == "init":
            cmd_init()

        elif choice == "config":
            cmd_config()

        elif choice == "status":
            from core.system_state import system_state
            from core.renderer import render_cli_status
            _safe_print(render_cli_status(system_state.snapshot()))

        elif choice == "report":
            cmd_report()

        elif choice == "launcher":
            cmd_launcher()

        elif choice == "hardware refresh":
            cmd_hardware_refresh()

        elif choice in ("?", "help", "h"):
            _safe_print("=== 可用命令 ===")
            _safe_print("  state             查看 system_state 全貌")
            _safe_print("  monitor           查看实时监控状态")
            _safe_print("  hardware          查看硬件信息")
            _safe_print("  hardware refresh  重新采集硬件信息")
            _safe_print("  snapshot list     查看快照列表")
            _safe_print("  snapshot create   创建新快照")
            _safe_print("  logs              查看日志计数")
            _safe_print("  init              初始化目录结构")
            _safe_print("  status            系统状态")
            _safe_print("  config            刷新配置文件")
            _safe_print("  report            生成分析报告")
            _safe_print("  q / quit          退出")

        else:
            _safe_print("[!] 未知命令: {}。输入 help 查看可用命令。".format(choice))

        _safe_print("")

    _safe_print("")
    _safe_print("感谢使用 DigitalLab，再见！")
    _safe_print("")


# ============================================================
#  命令行入口
# ============================================================

def _cli_mode():
    parser = argparse.ArgumentParser(
        prog="dlab",
        description="DigitalLab - 个人数字实验室 (工具 + 实验 + AI助手)",
    )
    parser.add_argument("--json-mode", action="store_true", help="JSON 行协议模式 (stdin/stdout)")
    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    subparsers.add_parser("init", help="初始化目录结构")
    subparsers.add_parser("status", help="显示系统状态")
    subparsers.add_parser("config", help="生成默认配置文件")

    # state / system 查询
    p_state = subparsers.add_parser("state", help="查看 system_state（全局状态中心）")
    state_subs = p_state.add_subparsers(dest="subcommand")
    state_subs.add_parser("monitor", help="查看 monitor 命名空间")
    state_subs.add_parser("hardware", help="查看 hardware 命名空间")
    state_subs.add_parser("snapshot", help="查看 snapshot 命名空间")
    state_subs.add_parser("logs", help="查看 logs 命名空间")

    p_hw = subparsers.add_parser("hardware", help="硬件信息")
    hw_subs = p_hw.add_subparsers(dest="subcommand")
    hw_subs.add_parser("info", help="显示已缓存硬件信息")
    hw_subs.add_parser("refresh", help="强制刷新硬件信息")

    p_monitor = subparsers.add_parser("monitor", help="查看系统监控")
    p_monitor.add_argument("--live", "-l", action="store_true", help="实时刷新模式")
    p_monitor.add_argument("--interval", "-n", type=float, default=2.0, help="刷新/采集间隔(秒)")
    p_monitor.add_argument("--alert-test", action="store_true", help="强制触发告警测试")
    p_monitor.add_argument("--daemon", action="store_true", help="启动后台守护模式")
    p_monitor.add_argument("--stop", action="store_true", help="停止守护进程")
    p_monitor.add_argument("--daemon-status", action="store_true", help="查看守护进程状态")
    p_monitor.add_argument("--compare", choices=["7d", "24h", "1h", "30m"], help="历史对比")

    p_launch = subparsers.add_parser("launcher", help="启动快捷面板")
    p_launch.add_argument("--add", type=str, default=None, metavar="NAME", help="添加快捷方式")
    p_launch.add_argument("--path", type=str, default=None, metavar="PATH", help="程序路径 (配合 --add)")
    p_launch.add_argument("--remove", type=str, default=None, metavar="NAME", help="删除快捷方式")

    p_report = subparsers.add_parser("report", help="生成分析报告")
    p_report.add_argument("--source", default="monitor", choices=["monitor"], help="数据源")
    p_report.add_argument("--days", type=int, default=None, help="读取最近 N 天数据")
    p_report.add_argument("--hours", type=int, default=None, help="读取最近 N 小时数据")

    # snapshot with subcommands
    p_snap = subparsers.add_parser("snapshot", help="系统快照管理")
    snap_subs = p_snap.add_subparsers(dest="subcommand")
    snap_subs.add_parser("list", help="列出所有快照")
    p_snap_del = snap_subs.add_parser("delete", help="删除快照")
    p_snap_del.add_argument("snap_id1", nargs="?", help="快照 ID")
    p_snap_rep = snap_subs.add_parser("report", help="生成快照报告")
    p_snap_rep.add_argument("snap_id1", nargs="?", help="快照 ID")
    p_snap_cmp = snap_subs.add_parser("compare", help="对比两个快照")
    p_snap_cmp.add_argument("snap_id1", nargs="?", help="快照 1 ID")
    p_snap_cmp.add_argument("snap_id2", nargs="?", help="快照 2 ID")
    p_snap_create = snap_subs.add_parser("create", help="创建新快照")
    p_snap_create.add_argument("--note", "-n", default="", help="备注说明")

    args = parser.parse_args()

    if args.json_mode:
        cmd_json_mode()
        return

    _CLI_COMMANDS = {
        "init": cmd_init,
        "status": cmd_status,
        "config": cmd_config,
        "monitor": cmd_monitor,
        "report": cmd_report,
        "launcher": cmd_launcher,
        "snapshot": cmd_snapshot,
        "state": cmd_system_state,
        "hardware": lambda a: (
            cmd_hardware_refresh(a) if getattr(a, "subcommand", None) == "refresh"
            else cmd_system_state(types.SimpleNamespace(subcommand="hardware"))
        ),
    }

    if args.command in _CLI_COMMANDS:
        _CLI_COMMANDS[args.command](args)
    else:
        parser.print_help()


def main():
    _setup_windows_console()
    _check_python()

    if os.environ.get("DLAB_DAEMON") != "1":
        lab_root = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
        config_path = os.path.join(lab_root, "config.json")
        from core.config_validator import run_validator, format_report
        report = run_validator(config_path)
        if report:
            _safe_print(format_report(report))
        from core.system_state import system_state
        from core.config import get_config
        cfg = get_config()
        dirs_status = []
        for name in ("tools", "logs", "experiments", "notes", "archive", "interface"):
            d = getattr(cfg, name + "_dir", "")
            dirs_status.append({"name": name, "ok": os.path.isdir(d) if d else False, "path": d or ""})
        system_state["status"] = {
            "python_version": _get_python_info(),
            "platform": _get_system_info(),
            "dirs": dirs_status,
        }

    if os.environ.get("DLAB_DAEMON") == "1":
        pidfile = os.environ.get("DLAB_DAEMON_PIDFILE", "")
        interval = int(os.environ.get("DLAB_DAEMON_INTERVAL", "60"))
        from core.daemon import run_daemon_loop
        run_daemon_loop(pidfile, interval)
        return

    from core.collector import start_collector
    start_collector()

    # 启动 NAS 远程监控
    from core.nas_monitor import start_nas_monitor
    start_nas_monitor()

    if len(sys.argv) > 1:
        _cli_mode()
    else:
        try:
            _state_repl()
        except KeyboardInterrupt:
            _safe_print("")
            _safe_print("已中断。")
            _safe_print("")
            sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        _safe_print("")
        _safe_print("已中断。")
        sys.exit(0)
    except Exception as e:
        _safe_print("[ERROR] {}".format(e))
        sys.exit(1)
