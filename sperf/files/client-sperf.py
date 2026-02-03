#!/usr/bin/env python
# -*- encoding:utf-8 -*-
# 客户端压测服务启动脚本（multiprocessing 并发版，Python 2.7）

import subprocess
import json
import argparse
import sys
import multiprocessing
import signal
import time
import os
reload(sys)
sys.setdefaultencoding('utf-8')

# ================= 进程组初始化 =================
try:
    os.setsid()
except:
    pass

GLOBAL_POOL = None
EXITING = False

# ================= 信号处理 =================
def signal_handler(signum, frame):
    global GLOBAL_POOL, EXITING
    EXITING = True
    print("收到信号 {}，正在清理进程...".format(signum))

    try:
        if GLOBAL_POOL:
            GLOBAL_POOL.terminate()
    except:
        pass

    try:
        # 先温和，再强杀
        os.killpg(os.getpid(), signal.SIGTERM)
        time.sleep(0.5)
        os.killpg(os.getpid(), signal.SIGKILL)
    except:
        pass

    os._exit(1)


# ================= 命令执行 =================
def run_cmd(cmd, timeout=90):
    p = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        shell=True,
        preexec_fn=os.setsid
    )

    start = time.time()
    while True:
        if p.poll() is not None:
            out = p.stdout.read()
            return out.decode('utf-8') if out else ""

        if time.time() - start > timeout:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except:
                pass
            return ""

        time.sleep(0.2)


# ================= 结果模板 =================
def create_result_template(**kwargs):
    base = {
        "protocol": "",
        "ip": "",
        "nic": "",
        "time_duration": 0,
        "app_send_bytes": 0,
        "app_recv_bytes": 0,
        "expect_conn_count": 0,
        "success_conn_count": 0,
        "failed_conn_count": 0,
        "target_test_bw": 0,
        "nic_tx_rate": 0,
        "nic_rx_rate": 0,
        "app_tx_rate": 0,
        "app_rx_rate": 0,
        "ping_loss": 0,
        "ping_rtt": 0,
        "tcp_rtt": 0,
        "retran": 0,
        "err_code": 0,
        "err_msg": ""
    }
    base.update(kwargs)
    return base


# ================= 构建 sc 命令 =================
def build_sc_command(ip, args):
    cmd = ["/usr/local/sc/sc"]
    cmd.append("-ip {}".format(ip))
    cmd.append("-bw {}".format(args.bandwidth))

    opt_map = {
        "press_type": "-type",
        "node_bandwidth": "-bpn",
        "time": "-t",
        "block_size": "-bs",
        "isp": "-isp",
        "cross_region_rate": "-ppr",
        "safe_loss_rate": "-safe_loss",
        "safe_retran": "-safe_retran",
        "safe_rtt": "-safe_rtt",
        "congestion": "-con"
    }

    for k, flag in opt_map.items():
        v = getattr(args, k, None)
        if v is not None:
            cmd.append("{} {}".format(flag, v))

    if args.press_status == "UDP":
        cmd.append("-u")
    if args.network_status == "V6":
        cmd.append("-6")
    if args.server_mode == "1":
        cmd.append("-s")
    if args.same_province == "1":
        cmd.append("-sp")
    if args.greedy_mode == "1":
        cmd.append("-g")
    if args.log == "1":
        cmd.append("-log true")

    return " ".join(cmd)


# ================= worker =================
def run_single_ip(task):
    ip, args_dict = task

    class Args(object):
        pass

    args = Args()
    for k, v in args_dict.items():
        setattr(args, k, v)

    cmd = build_sc_command(ip, args)
    out = run_cmd(cmd)

    if not out:
        return create_result_template(
            ip=ip,
            err_code=9997,
            err_msg="sc 执行失败或超时"
        )

    lines = out.splitlines()
    for i, line in enumerate(lines):
        if "getRkeyAndSn" in line and i + 1 < len(lines):
            try:
                data = json.loads(lines[i + 1].strip())
                return create_result_template(**data)
            except Exception as e:
                return create_result_template(
                    ip=ip,
                    err_code=9999,
                    err_msg="JSON 解析失败: {}".format(e)
                )

    return create_result_template(
        ip=ip,
        err_code=9998,
        err_msg="未找到压测结果"
    )


# ================= 并发入口（核心） =================
def start_sperf(iplist, args):
    global GLOBAL_POOL

    args_dict = vars(args)
    cpu_cnt = multiprocessing.cpu_count()
    worker_num = max(1, min(len(iplist), cpu_cnt - 1 if cpu_cnt > 1 else 1))

    pool = multiprocessing.Pool(worker_num)
    GLOBAL_POOL = pool

    tasks = [(ip, args_dict) for ip in iplist]
    async_results = []
    results = []

    for t in tasks:
        async_results.append(pool.apply_async(run_single_ip, (t,)))

    try:
        for ar in async_results:
            results.append(ar.get(timeout=(args.time or 90) + 30))
    except KeyboardInterrupt:
        signal_handler(signal.SIGINT, None)
    finally:
        pool.close()
        pool.join()

    return results


# ================= argparse 校验 =================
def allow_empty_or_choices(allowed):
    def f(v):
        if not v:
            return None
        if v not in allowed:
            raise argparse.ArgumentTypeError("必须是: {}".format(",".join(allowed)))
        return v
    return f

def allow_empty_or_int(v):
    if not v:
        return None
    return int(v)


# ================= main =================
def main():
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    parser = argparse.ArgumentParser("sperf multiprocessing runner")

    parser.add_argument("--bandwidth", required=True, type=int)
    parser.add_argument("--iplist", required=True)

    parser.add_argument("--node_bandwidth", type=allow_empty_or_int)
    parser.add_argument("--time", type=allow_empty_or_int)
    parser.add_argument("--block_size", type=allow_empty_or_int)
    parser.add_argument("--isp", type=allow_empty_or_int)
    parser.add_argument("--cross_region_rate", type=allow_empty_or_int)
    parser.add_argument("--safe_loss_rate", type=allow_empty_or_int)
    parser.add_argument("--safe_retran", type=allow_empty_or_int)
    parser.add_argument("--safe_rtt", type=allow_empty_or_int)

    parser.add_argument("--press_type", type=allow_empty_or_choices(["tx", "rx"]))
    parser.add_argument("--network_status", type=allow_empty_or_choices(["V4", "V6"]))
    parser.add_argument("--press_status", type=allow_empty_or_choices(["TCP", "UDP"]))
    parser.add_argument("--congestion", type=allow_empty_or_choices(["cubic", "bbr"]))

    parser.add_argument("--server_mode", type=allow_empty_or_choices(["0", "1"]))
    parser.add_argument("--same_province", type=allow_empty_or_choices(["0", "1"]))
    parser.add_argument("--greedy_mode", type=allow_empty_or_choices(["0", "1"]))
    parser.add_argument("--log", type=allow_empty_or_choices(["0", "1"]))

    args = parser.parse_args()
    iplist = [i.strip() for i in args.iplist.split(",") if i.strip()]

    results = start_sperf(iplist, args)
    print(json.dumps(results, ensure_ascii=False).encode('utf-8'))


if __name__ == "__main__":
    main()
