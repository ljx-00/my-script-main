#!/usr/bin/env python
# -*- coding: utf-8 -*-
import json
import subprocess
import sys
import time
import os
import glob
import urllib2
import ssl
import re
import urllib
import socket
from datetime import datetime, timedelta
socket.setdefaulttimeout(5)  
reload(sys)
sys.setdefaultencoding('utf-8')

def run_shell_cmd(cmd):
    """执行Shell命令并返回输出结果，失败返回空字符串"""
    try:
        result = subprocess.check_output(
            cmd,
            stderr=subprocess.STDOUT,
            shell=True
        )
        return result
    except Exception:
        return ""


def read_text_line_by_line(f):
    """按行读取文件内容，返回生成器"""
    with open(f) as fp:
        for line in fp:
            yield line


def read_key_value(f, sp="="):
    """读取键值对文件，按分隔符拆分，返回生成器"""
    for line in read_text_line_by_line(f):
        yield line.strip().split(sp)

def get_mac():
    mac_path = "/etc/machine-id"
    for line in read_text_line_by_line(mac_path):
        return line.strip()


def get_business_info():
    """查询业务类型"""
    url = "https://service.chxyun.cn/client/node/queryNodeInfoByAdmin"
    mac = get_mac()
    mac_body = json.dumps({"mac": mac})

    headers = {
        'Authorization': 'Bearer 7552E7071B118CBFFEC8C930455B4297',
        'Content-Type': 'application/json'
    }
    
    try:
        req = urllib2.Request(url, mac_body, headers)

        if hasattr(ssl, '_create_unverified_context'):
            ssl_context = ssl._create_unverified_context()
            response = urllib2.urlopen(req, context=ssl_context)
        else:
            response = urllib2.urlopen(req)
        
        resp_data = response.read()
        
        # 直接解析JSON
        data_tmp = json.loads(resp_data)
        business_tmp = data_tmp.get("data", {}).get("business_type")
        
        if business_tmp:
            return business_tmp  
        else:
            return None
        
    except:
        return None

def check_k_is_block():
    """检查K是否拉黑"""
    try:
        with open('/usr/local/ksp2p-comm/ks.sh', 'r') as f:
            content = f.read()
        match = re.search(r'--guid=(\S+)', content)
        if match:
            guid = match.group(1)
    except:
        return False
    date_time_tmp = datetime.now() - timedelta(days=1)
    date_time = date_time_tmp.strftime("%Y%m%d")
    url = "http://103.215.140.118:4433/provider/lfsy3289476/{}/limitNodeList/limitNodeList.txt?wework_cfm_code=OEjWajEpq9AVo%2B08KWQl5NwNwNfjoAtA%2B0WTsetr3wMCHwSa7KagTuk7Uv27wzp%2Fv0zUFqI%2Fk7mzXq%2BnWSlwvr6TyAmasHGAHTU5AVYw%2FkAe8x3bAggPfvz2VQqBGVrE%2BWZvYlAY%2Fex9".format(date_time)
    try:
        if hasattr(ssl, '_create_unverified_context'):
            ssl_context = ssl._create_unverified_context()
            response = urllib2.urlopen(url, context=ssl_context)
        else:
            response = urllib2.urlopen(url)
        
        resp_data = response.read().decode('utf-8')
        lines = resp_data.splitlines()
        for line in lines:
            if guid in line:
                return True
        return False
    except:
        return False

def business_status_check():
    business = get_business_info()
    if business and (u"快" in business or "K" in business or u"酷" in business):
        if check_k_is_block():
            return u"有拉黑记录"
        
    return None

def get_bandwidth_usage():
    """获取带宽利用率"""
    # 基础配置
    prom_url = "https://monitor.9yb.life/api/v1/query_range"
    instance_id = ""
    ignore_devices = r"lo|docker0|bond0|dummy0|tunl0|macvlan.*|veth.*|br-.*|virbr|vmnet|cni|tap|tun|bridge|dummy0|@|ppp.*"

    # 获取hostname(核心标识)
    hostname = u"unknown"
    try:
        hostname = get_mac()
    except:
        pass

    instance_id = hostname

    # 获取总可用带宽
    total_bandwidth = 0
    try:
        output = subprocess.check_output(["smallnode_control", "-l", "--json"], stderr=subprocess.STDOUT)
        data = json.loads(output)
        total_bandwidth = data.get('total_bandwidth', 0)
    except:
        pass

    # 异常处理：总带宽为0直接返回None
    if total_bandwidth == 0:
        return None

    # 转换总带宽单位(MB→Bits)
    total_bandwidth_bits = total_bandwidth * 1024 * 1024

    # 获取主网卡列表
    main_ifaces = ""
    try:
        output = subprocess.check_output(["ip", "-br", "a"], stderr=subprocess.STDOUT)
        filtered = []
        for line in output.splitlines():
            if not re.search(ignore_devices, line):
                iface = line.split()[0]
                filtered.append(iface)
        if filtered:
            main_ifaces = "|".join(filtered)
    except:
        pass

    if not main_ifaces:
        return None

    # 时间区间(近1小时)
    end_ts = int(time.time())
    start_ts = end_ts - 3600

    # 构建PromQL查询语句
    query = (
        "sum(irate(node_network_transmit_bytes_total{device=~\"%s\","
        "instance=~\"%s\",process!~\"^PID_.*\"}) * 8)" % (main_ifaces, instance_id)
    )

    # 构建完整URL
    params = {
        'query': query,
        'start': str(start_ts),
        'end': str(end_ts),
        'step': '60s'
    }
    query_string = urllib.urlencode(params)
    full_url = "%s?%s" % (prom_url, query_string)

    # 调用Prometheus API
    avg_bandwidth = 0
    try:
        if hasattr(ssl, '_create_unverified_context'):
            ssl_context = ssl._create_unverified_context()
            response = urllib2.urlopen(full_url, context=ssl_context)
        else:
            response = urllib2.urlopen(full_url)
        
        resp_data = response.read()
        data = json.loads(resp_data)
        
        # 解析平均带宽
        result = data.get('data', {}).get('result', [])
        if result and len(result) > 0:
            values = result[0].get('values', [])
            if values:
                nums = [float(v[1]) for v in values if v[1] is not None]
                if nums:
                    avg_bandwidth = sum(nums) / len(nums)
    except:
        return None

    # 计算并输出利用率
    usage_ratio = "%.2f" % ((avg_bandwidth / total_bandwidth_bits) * 100)
    return usage_ratio


class SmallnodeControl(object):
    """基础网络控制类，获取网络接口信息"""
    def __init__(self):
        pass

    def network_check(self):
        """调用smallnode_control工具获取网络接口列表(JSON格式)"""
        try:
            cmd = "smallnode_control -l --json"
            data_string = run_shell_cmd(cmd)
            data_dict = json.loads(data_string)
            return data_dict["interface_list"]
        except:
            return None


class NetworkCheck(SmallnodeControl):
    """网络状态检查类，筛选掉线接口"""
    def ppp_down_check(self):
        """检查DOWN状态的接口，返回账号或IP列表"""
        ppp_down = []
        ppp_list = self.network_check()
        if ppp_list:
            for ppp in ppp_list:
                if ppp["status"] == "DOWN":
                    if "ppp" in ppp["interface"]:
                        ppp_down.append(str(ppp["username"]))
                    else:
                        ppp_down.append(str(ppp["db_ip"]))
            return ppp_down
        else:
            return None


class DISKs(object):
    """磁盘基础信息类，识别系统盘、数据盘及物理磁盘"""
    def __init__(self):
        pass

    def get_boot_partition(self, f="/proc/mounts"):
        """获取/boot分区的设备名(如sda1)"""
        for line in read_text_line_by_line(f):
            elements = line.split()
            if elements[1] == "/boot":
                return os.path.basename(elements[0])
        return None

    def get_system_disk(self):
        """获取系统盘设备名(如sda)"""
        bp = self.get_boot_partition()
        if not bp:
            return None
        for name in glob.glob("/sys/block/*"):
            if os.path.exists("{0}/{1}".format(name, bp)):
                return os.path.basename(name)
        return None

    def disk_path(self, name):
        """返回磁盘在/sys中的路径"""
        return "/sys/block/{0}".format(name)

    def is_virtual(self, name):
        """判断是否为虚拟磁盘"""
        virtual_path = "/sys/devices/virtual/block/{0}".format(name)
        return os.path.exists(virtual_path)

    def is_removable(self, name):
        """判断是否为可移动磁盘"""
        removable_file = "/sys/block/{}/removable".format(name)
        if os.path.exists(removable_file):
            try:
                with open(removable_file, 'r') as f:
                    rm_value = f.read().strip()
                    if  not rm_value:
                        return False
                    elif rm_value == '0':
                        return False
                    elif rm_value == '1':
                        return True
            except Exception:
                pass

        return False
    
    def is_disk(self, name):
        """判断是否为物理磁盘"""
        if name.startswith(("sr", "fd")): 
            return False
        path = self.disk_path(name)
        uevent_path = "{0}/uevent".format(path)
        if not os.path.exists(uevent_path):
            return False
        _map = {k: v for k, v in read_key_value(uevent_path)}
        return _map.get("DEVTYPE") == "disk" and "DEVNAME" in _map

    def get_data_disks(self):
        """获取所有数据盘(排除系统盘和虚拟盘)"""
        system_disk = self.get_system_disk()
        if not system_disk:
            return []
        data_disks = []
        for name in glob.glob("/sys/block/*"):
            disk = os.path.basename(name)
            if self.is_disk(disk) and not self.is_virtual(disk)  and not self.is_removable(disk) and disk != system_disk:
                data_disks.append(disk)
        return data_disks

    def get_all_disks(self):
        """获取所有物理磁盘(含系统盘，排除虚拟盘)"""
        all_disks = []
        for name in glob.glob("/sys/block/*"):
            disk = os.path.basename(name)
            if self.is_disk(disk) and not self.is_virtual(disk) and not self.is_removable(disk):
                all_disks.append(disk)
        return all_disks


class DISKCheck(DISKs):

    """磁盘状态检查类，对比历史磁盘及判断系统盘状态"""
    def __init__(self):
        super(DISKCheck, self).__init__()

    def get_disk_history(self):
        """读取历史磁盘记录(/var/log/mx-cIndicator/previous_disks.txt)"""
        disk_dict_history = {}
        try:
            cmd = "cat /var/log/mx-cIndicator/previous_disks.txt"
            disk_string = run_shell_cmd(cmd)
            if not disk_string:
                return None
            for line in disk_string.strip().splitlines():
                parts = line.split()
                if len(parts) == 2 and not parts[0].startswith(("sr", "fd")): 
                    disk_dict_history[parts[0]] = parts[1]
            return disk_dict_history
        except:
            return None

    def compare_disks(self):
        """对比当前磁盘与历史磁盘，返回丢失的磁盘"""
        disk_info_history = self.get_disk_history()
        if not disk_info_history:
            return None
        disk_info_now = self.get_all_disks()

        history_set = set(disk_info_history.keys())
        now_set = set(disk_info_now)
        removed = history_set - now_set
        return removed if removed else None

    def check_only_system(self):
        """判断是否仅存在系统盘"""
        system_disk = self.get_system_disk()
        all_disks = self.get_all_disks()
        if len(all_disks) == 1 and system_disk in all_disks:
            return "only_system"
        return None


class MountCheck(DISKs):
    """磁盘挂载检查类，验证数据盘挂载状态"""
    def __init__(self):
        super(MountCheck, self).__init__()

    def check_only_disk_mount(self, disk_name):
        """检查磁盘本身是否已挂载"""
        cmd = "lsblk -o NAME,MOUNTPOINT -n | grep -w {0}".format(disk_name)
        mount_string = run_shell_cmd(cmd)
        if not mount_string:
            return False
        for line in mount_string.strip().splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] != "":
                return True
        return False

    def check_disk_partition_mount(self, disk_name):
        """检查磁盘分区是否已挂载"""
        cmd = "ls /sys/block/{0} | grep {0}".format(disk_name)
        part_string = run_shell_cmd(cmd)
        parts = part_string.strip().splitlines()
        if not parts:
            return False
        for part in parts:
            if not self.check_only_disk_mount(part):
                return False
        return True

    def check_disk_have_dm(self, disk_name):
        """检查磁盘是否属于LVM逻辑卷(dm设备)"""
        dm_path = "/sys/block/dm-*/slaves"
        cmd = "ls {0} | grep -w {1}".format(dm_path, disk_name)
        return bool(run_shell_cmd(cmd))

    def check_have_docker(self):
        """检查是否存在zjcdnnon80容器"""
        cmd = "docker ps --filter 'name=zjcdnnon80' | grep -q 'zjcdnnon80'"
        return subprocess.call(cmd, shell=True) == 0

    def check_disk_mount(self, disk_name):
        """检查磁盘是否已挂载(含特殊场景)"""
        if (not self.check_only_disk_mount(disk_name) and
                not self.check_disk_partition_mount(disk_name) and
                not self.check_disk_have_dm(disk_name) and
                not self.check_have_docker()):
            return u"{0} umount".format(disk_name)
        else:
            return u"{0} mounted".format(disk_name)

    def check_mount_result(self):
        """返回所有数据盘的挂载状态"""
        mount_info = []
        for disk_name in self.get_data_disks():
            result = self.check_disk_mount(disk_name)
            if result is not None:
                mount_info.append(result)
        return mount_info


class CPUInfo(object):
    """CPU信息类，获取使用率和温度"""
    def get_cpu_usage(self):
        """计算CPU使用率(基于/proc/stat)"""
        try:
            # 第一次读取CPU状态
            cmd1 = "cat /proc/stat | grep '^cpu '"
            stat1 = run_shell_cmd(cmd1)
            if not stat1:
                return None
            parts1 = stat1.split()
            total1 = sum(int(x) for x in parts1[1:8])
            idle1 = int(parts1[4]) + (int(parts1[5]) if len(parts1) > 5 else 0)

            # 等待0.5秒后第二次读取
            time.sleep(0.5)

            # 第二次读取CPU状态
            cmd2 = "cat /proc/stat | grep '^cpu '"
            stat2 = run_shell_cmd(cmd2)
            if not stat2:
                return None
            parts2 = stat2.split()
            total2 = sum(int(x) for x in parts2[1:8])
            idle2 = int(parts2[4]) + (int(parts2[5]) if len(parts2) > 5 else 0)

            # 计算使用率
            total_diff = total2 - total1
            idle_diff = idle2 - idle1
            if total_diff > 0:
                return round(100 * (1 - float(idle_diff) / total_diff), 2)
            return None
        except Exception:
            return None

    def cpu_temp(self):
        """获取CPU核心温度(基于/sys/class/thermal)"""
        cpu_list = []
        cmd = "cat /sys/class/thermal/thermal_zone*/temp"
        cpu_t_string = run_shell_cmd(cmd)
        if not cpu_t_string:
            return None
        core_num = 0
        for line in cpu_t_string.splitlines():
            core_num += 1
            try:
                temperature = int(line) / 1000  # 转换为摄氏度
                cpu_list.append({str(core_num): int(temperature)})
            except Exception:
                continue
        return cpu_list


class MemoryInfo(object):
    """内存信息类，获取内存使用率"""
    def get_memory_usage(self):
        """计算内存使用率(基于/proc/meminfo)"""
        try:
            cmd = "cat /proc/meminfo"
            mem_info = run_shell_cmd(cmd)
            if not mem_info:
                return None

            mem_data = {}
            for line in mem_info.splitlines():
                if ':' in line:
                    key, value = line.split(':', 1)
                    key = key.strip()
                    value_parts = value.strip().split()
                    if value_parts:
                        try:
                            mem_data[key] = int(value_parts[0])
                        except ValueError:
                            continue

            mem_total = mem_data.get('MemTotal', 0)
            if mem_total <= 0:
                return None

            # 优先使用MemAvailable计算可用内存
            if 'MemAvailable' in mem_data:
                mem_avail = mem_data['MemAvailable']
            else:
                mem_free = mem_data.get('MemFree', 0)
                buffers = mem_data.get('Buffers', 0)
                cached = mem_data.get('Cached', 0)
                mem_avail = mem_free + buffers + cached

            return round(100 * (1 - float(mem_avail) / mem_total), 2)
        except Exception:
            return None


class TcpRetry(object):
    """TCP重传率检查类"""
    def tcp_info(self):
        """计算TCP重传率(基于netstat -s)"""
        try:
            cmd = "netstat -s"
            # 第一次采样
            count1 = run_shell_cmd(cmd).strip().split('\n')
            time.sleep(5)
            # 第二次采样
            count2 = run_shell_cmd(cmd).strip().split('\n')

            stats = {}
            # 解析第一次结果
            for line in count1:
                if "segments send out" in line:
                    stats["out1"] = int(line.split()[0])
                elif "segments retransmited" in line:
                    stats["retrans1"] = int(line.split()[0])
            # 解析第二次结果
            for line in count2:
                if "segments send out" in line:
                    stats["out2"] = int(line.split()[0])
                elif "segments retransmited" in line:
                    stats["retrans2"] = int(line.split()[0])

            # 计算重传率
            out_diff = stats["out2"] - stats["out1"]
            retrans_diff = stats["retrans2"] - stats["retrans1"]
            if out_diff <= 0:
                return 0.0
            retrans_rate = (float(retrans_diff) / out_diff) * 100
            return round(retrans_rate, 2)
        except Exception:
            return None


class HardwareCheck(DISKs):
    """硬件信息类，获取磁盘IO和序列号"""
    def __init__(self):
        super(HardwareCheck, self).__init__()

    def io_check(self):
        """获取磁盘IO延时及序列号(基于iostat)"""
        hardware_list = []
        data_disks = self.get_data_disks()
        system_disk = self.get_system_disk()
        if not (data_disks or system_disk):
            return None

        cmd = "iostat -dx 3 1"
        io_data_string = run_shell_cmd(cmd)
        if not io_data_string:
            return None

        for line in io_data_string.splitlines()[3:-1]:
            parts = line.split()
            if len(parts) < 12:
                continue  # 跳过格式异常的行
            sata = parts[0]
            # 处理数据盘(sd开头)
            if sata in data_disks and sata.startswith("sd"):
                cmd_sn = "lsblk --nodeps -no serial /dev/{0}".format(parts[0])
                sn = run_shell_cmd(cmd_sn).strip().split('\n')[0]
                hardware_list.append({
                    "disk_name": parts[0],
                    "disk_sn": sn,
                    "r_io": float(parts[10]),
                    "w_io": float(parts[11])
                })
            # 处理数据盘(nv开头)
            elif sata in data_disks and sata.startswith("nv"):
                cmd_sn = "cat /sys/class/block/{0}/device/serial".format(parts[0])
                sn = run_shell_cmd(cmd_sn).strip().split('\n')[0]
                hardware_list.append({
                    "disk_name": parts[0],
                    "disk_sn": sn,
                    "r_io": float(parts[10]),
                    "w_io": float(parts[11])
                })
            # 处理系统盘(sd开头，对应dm-0)
            elif sata == "dm-0" and system_disk and system_disk.startswith("sd"):
                cmd_sn = "lsblk --nodeps -no serial /dev/{0}".format(system_disk)
                sn = run_shell_cmd(cmd_sn).strip().split('\n')[0]
                hardware_list.append({
                    "disk_name": system_disk,
                    "disk_sn": sn,
                    "r_io": float(parts[10]),
                    "w_io": float(parts[11])
                })
            # 处理系统盘(nv开头，对应dm-0)
            elif sata == "dm-0" and system_disk and system_disk.startswith("nv"):
                cmd_sn = "cat /sys/class/block/{0}/device/serial".format(system_disk)
                sn = run_shell_cmd(cmd_sn).strip().split('\n')[0]
                hardware_list.append({
                    "disk_name": system_disk,
                    "disk_sn": sn,
                    "r_io": float(parts[10]),
                    "w_io": float(parts[11])
                })
        return hardware_list 




def format_output(
    ppp_down, lost_disk, only_system, disk_mount,
    cpu_usage, cpu_temp, memory_usage, tcp_retry, disk_io, business_failure
):


   # 异常汇总
    all_check_result = []
    # 1. 网络异常(掉线接口)：列表转字符串
    if ppp_down:
        all_check_result.append(u"掉线线路为：{}".format(",".join(ppp_down)))


    # 2. 磁盘异常(丢失)：集合/列表转字符串
    if lost_disk:
        lost_disk_str = ",".join(lost_disk)
        all_check_result.append(u"丢失磁盘为：{}".format(lost_disk_str))


    # 3. 仅系统盘：转换为"是"/"否"
    if only_system == "only_system":
        all_check_result.append(u"系统只存在一个系统盘")

    # 4. 未挂载磁盘：提取未挂载的磁盘名
    umount_disks = [status.split()[0] for status in disk_mount if "umount" in status]
    if umount_disks:
        umount_disks_str = ",".join(umount_disks) 
        all_check_result.append(u"未挂载磁盘为：{}".format(umount_disks_str))

    # 5. CPU高温核心
    high_temp_cores = []
    if cpu_temp:
        for core in cpu_temp:
            core_num = list(core.keys())[0]
            temp = list(core.values())[0]
            if temp > 80:
                high_temp_cores.append(u"第{0}扇区({1}℃)".format(core_num, temp))
   
    if high_temp_cores:
        high_temp_str = "; ".join(high_temp_cores) 
        all_check_result.append(u"CPU高温核心: {}".format(high_temp_str))

    # 6. 磁盘IO异常：提取超阈值的IO信息
    high_io_disks = []
    if disk_io:
        for disk in disk_io:
            disk_name = disk.get("disk_name")
            disk_sn = disk.get("disk_sn")
            r_io = disk.get("r_io", 0)
            w_io = disk.get("w_io", 0)
            io_issues = []
            if r_io > 10:
                io_issues.append(u"读延时 {0}ms".format(r_io))
            if w_io > 100:
                io_issues.append(u"写延时 {0}ms".format(w_io))
            if io_issues:
                high_io_disks.append(u"磁盘{0}(SN:{1}) {2}".format(disk_name, disk_sn, u', '.join(io_issues)))
    if high_io_disks:
        high_io_str = "; ".join(high_io_disks) 
        all_check_result.append(u"磁盘IO异常:{}".format(high_io_str)) 

    # 7. 业务故障
    if business_failure:
        business_failure_str = business_failure 
        all_check_result.append(u"业务故障:{}".format(business_failure_str))

    # 9. CPU使用率
    if cpu_usage > 90:
        all_check_result.append(u"CPU使用率过高: {}%".format(cpu_usage))

    # 10. 内存使用率
    if memory_usage > 80:
        all_check_result.append(u"内存使用率过高: {}%".format(memory_usage))
    # 11. TCP重传率
    if tcp_retry > 2:
        all_check_result.append(u"TCP重传率过高: {}%".format(tcp_retry))

    all_check_result_str = u"; ".join(all_check_result) if all_check_result else u"无异常"

    if all_check_result_str != u"无异常":
        status = u"异常"  
    else:
        status = u"正常"
    output = {
        "health_status": status,
        "health_content": all_check_result_str
    }
    return output



def main():
    """主函数：初始化检查类、采集指标、格式化输出"""
    # 初始化检查类
    network = NetworkCheck()
    disk = DISKCheck()
    mount = MountCheck()
    cpu = CPUInfo()
    memory = MemoryInfo()
    tcp = TcpRetry()
    disks_io = HardwareCheck()

    # 采集指标
    ppp_down = network.ppp_down_check()
    lost_disk = disk.compare_disks()
    only_system = disk.check_only_system()
    disk_mount = mount.check_mount_result()
    cpu_usage = cpu.get_cpu_usage()
    cpu_temp = cpu.cpu_temp()
    memory_usage = memory.get_memory_usage()
    tcp_retry = tcp.tcp_info()
    disk_io = disks_io.io_check()
    #bandwidth_usage = get_bandwidth_usage()
    business_failure = business_status_check()
    # 格式化输出
    output = format_output(
        ppp_down, lost_disk, only_system, disk_mount,
        cpu_usage, cpu_temp, memory_usage, tcp_retry, disk_io, business_failure
    )
    return output



if __name__ == "__main__":
    output = main()
    sys.stdout.write(json.dumps(output, ensure_ascii=False))
