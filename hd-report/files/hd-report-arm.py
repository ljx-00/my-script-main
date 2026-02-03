#!/usr/bin/python2
# -*- coding: utf-8 -*-
import os
import glob
import socket
import struct
import subprocess
import io

def to_unicode(s):
    if isinstance(s, bytes):
        return s.decode('utf-8')
    return s

def read_text(f):
    with open(f) as fp:
        return fp.read()

def read_bypass_failure(f):
    try:
        return read_text(f).strip()
    except:
        pass
    return None

def read_key_value(f, sp="="):
    for line in read_text_line_by_line(f):
        yield line.strip().split(sp)

def read_text_line_by_line(filepath):
    # Python2和Python3兼容的逐行读取文本文件生成器
    with io.open(filepath, mode='r', encoding='utf-8') as f:
        for line in f:
            yield line

class CPUs(object):
    __cpus = {}

    class CPU(object):
        def __init__(self, processor, cpu_part=None, cpu_architecture=None, **kw):
            self.processor = processor
            if cpu_part and cpu_architecture:
                self.model_name = u"ARM cpu_part:{} arch:{}".format(cpu_part, cpu_architecture)
            elif cpu_part:
                self.model_name = u"ARM cpu_part:{}".format(cpu_part)
            elif cpu_architecture:
                self.model_name = u"ARM arch:{}".format(cpu_architecture)
            else:
                self.model_name = u"ARM Unknown"
            self.cpus = 1

        def inc(self):
            self.cpus += 1

        def as_dict(self):
            return {
                "model": self.model_name,
                "cpus": self.cpus
            }

    @classmethod
    def initialize(cls, f="/proc/cpuinfo"):
        _map = {}
        for line in read_text_line_by_line(f):
            line = line.strip()
            if not line:
                if "processor" in _map:
                    cls.create_cpu(cls.CPU(
                        processor=_map.get("processor"),
                        cpu_part=_map.get("CPU_part"),
                        cpu_architecture=_map.get("CPU_architecture")
                    ))
                _map.clear()
                continue

            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            k = k.strip().replace(" ", "_")
            v = v.strip()
            _map[k] = v

        if "processor" in _map:
            cls.create_cpu(cls.CPU(
                processor=_map.get("processor"),
                cpu_part=_map.get("CPU_part"),
                cpu_architecture=_map.get("CPU_architecture")
            ))

    @classmethod
    def create_cpu(cls, cpu):
        key = cpu.model_name
        if key in cls.__cpus:
            cls.__cpus[key].cpus += cpu.cpus  # 累加cpus数量
        else:
            cls.__cpus[key] = cpu

    @classmethod
    def cpus(cls):
        return cls.__cpus.values()

    @classmethod
    def as_dict(cls):
        return {"cpu":
            [cpu.as_dict() for cpu in cls.cpus()]
        }

class DDParser:
    def __init__(self, text):
        self.text = text
        self._times = None

    @property
    def times(self):
        if not self._times:
            self.set_times()
        return self._times

    def set_times(self):
        text = self.text.strip()
        lines = text.split("\n")
        snippets = lines[-1].split(",")
        times, metric = snippets[1].split()
        self._times = float(times.strip())

def get_randint(maxm=150000000):
    import random
    return random.randint(0, maxm)

def times_by_dd_cmd(name):
    """随机读测试读性能"""
    path = "/dev/{}".format(name)
    if not os.path.exists(path):
        return

    rnd = get_randint()
    cmd = "dd if={} of=/dev/null bs=512 count=1 skip={}".format(path, rnd)

    subp = subprocess.Popen(
        cmd, shell=True, 
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    subp.wait()
    if subp.returncode != 0:
        return

    ret = subp.communicate()
    output = to_unicode(ret[1])  # 兼容py2/3，确保是字符串
    dd = DDParser(output)
    return dd.times

def is_ssd_from_dd_test(name):
    """通过dd命令来测试是否是ssd盘"""
    total_times = 0
    total_step = 10  # 测试10次取平均值
    finished_step = 0

    for step in range(total_step):
        times = times_by_dd_cmd(name)
        if times:
            total_times = total_times + times
            finished_step = finished_step + 1

    if finished_step == 0:
        return False

    average = total_times / finished_step
    if average < 0.002:  # 取个折衷值吧
        return True

    return False

def is_ssd_from_rotational(name):
    """如果为0，那么是ssd，如果是1，则不一定"""
    path = "/sys/block/{}/queue/rotational".format(name)
    text = read_bypass_failure(path)
    if text == "0":
        return True

    return False

def is_ssd(name):
    return is_ssd_from_rotational(name) or is_ssd_from_dd_test(name)

def get_boot_partition(f="/proc/mounts"):
    for line in read_text_line_by_line(f):
        elements = line.split()
        if elements[1] == "/boot":
            return os.path.basename(elements[0])

def get_system_disk():
    """查看系统盘"""
    bp = get_boot_partition()
    for name in glob.glob("/sys/block/*"):
        if os.path.exists("{}/{}".format(name, bp)):
            return os.path.basename(name)

class Disks:
    """用于获取所有的硬盘"""
    __disks = []

    sys_disk = get_system_disk()

    class Disk:
        def __init__(self, name):
            self.name = name
            self._path = "/sys/block/{}".format(name)
            self._system = Disks.sys_disk == name

        def get_file(self, name):
            return "{}/{}".format(self._path, name)

        @property
        def size(self):
            size = subprocess.check_output("blockdev --getsize64 /dev/{}".format(self.name).split())
            size = to_unicode(size).strip()
            if size.isdigit():
                return float(size)

            return 0

        @property
        def system(self):
            return self._system

        @system.setter
        def system(self, value):
            self._system = value

        def is_ssd(self):
            return is_ssd(self.name)

        def is_virtual(self):
            f = "/sys/devices/virtual/block/{}".format(self.name)
            return os.path.exists(f)

        def is_removable(self):
            f = "/sys/block/{}/removable".format(self.name)
            value = read_bypass_failure(f)
            return str(value).strip() == "1"

        def is_disk(self):
            f = "{}/uevent".format(self._path)
            _map = {k:v for k,v in read_key_value(f)}
            if _map.get("DEVTYPE", None) == "disk" and "DEVNAME" in _map:
                return True

            return False

        def as_dict(self):
            return {
                "name": self.name,
                "size": self.size,
                "ssd": self.is_ssd(),
                "system": self.system
            }

    @classmethod
    def initialize(cls):
        system = get_system_disk()
        for name in glob.glob("/sys/block/*"):
            disk = cls.Disk(os.path.basename(name))
            if disk.name == system:
                disk.system = True
            cls.__disks.append(disk)

    @classmethod
    def disks(cls):
        return cls.__disks

    @classmethod
    def as_disk(cls):
        return {"disk": [
            disk.as_dict() for disk in cls.disks() if not disk.is_virtual() 
                and not disk.is_removable() 
                and disk.is_disk()
                and disk.size > 100 * 1024 * 1024 * 1024
        ]}

def run_shell_cmd(cmd):
    output = subprocess.check_output(cmd, shell=True)
    return to_unicode(output)

def ips_from_ip_addr(name):
    ip_addr_cmd = "ip -br -4 addr show dev {}".format(name)
    ip_addr_result = run_shell_cmd(ip_addr_cmd)
    ip_addr_result = ip_addr_result.strip()
    if not ip_addr_result:
        return None

    ip_addrs = ip_addr_result.split()[2:]
    return ip_addrs

def cidr_to_netmask(cidr):
    network, net_bits = cidr.split('/')
    host_bits = 32 - int(net_bits)
    netmask = socket.inet_ntoa(struct.pack('!I', (1 << 32) - (1 << host_bits)))
    return network, netmask

def netmask_as_dict(cidr):
    network, netmask = cidr_to_netmask(cidr)
    return {
        "ip": network,
        "netmask": netmask
    }

def up_adapter(name):
    """尝试启动网卡，这样便于获取speed"""
    cmd = "ip link set up dev {}".format(name)
    subprocess.call(cmd, shell=True)

class Adapters:

    __adapters = []

    class Adapter:
        """主要为了查找物理网卡"""
        def __init__(self, name):
            self.name = name
            self._path = "/sys/class/net/{}".format(name)

            self.ips = ips_from_ip_addr(name) or []

            up_adapter(self.name)

        def get_file(self, name):
            return "{}/{}".format(self._path, name)

        @property
        def address(self):
            return read_bypass_failure(self.get_file("address"))

        @property
        def speed(self):
            speed = read_bypass_failure(self.get_file("speed"))
            if speed:
                try:
                    return int(speed)
                except:
                    return None
            return None

        @property
        def status(self):
            return read_bypass_failure(self.get_file("operstate"))

        def is_virtual(self):
            """我们只需要物理网卡"""
            f = "/sys/devices/virtual/net/{}".format(self.name)
            return os.path.exists(f)

        def as_dict(self):
            return {
                "name": self.name,
                "address": self.address,
                "speed": self.speed,
                "status": self.status,
                "ips": [netmask_as_dict(cidr) for cidr in self.ips]
            }

    @classmethod
    def initialize(cls):
        for path in glob.glob("/sys/class/net/*"):
            if os.path.isfile(path):
                continue

            adapter = cls.Adapter(os.path.basename(path))
            cls.__adapters.append(adapter)

    @classmethod
    def adapters(cls):
        return cls.__adapters

    @classmethod
    def as_dict(cls):
        return {"adapter":[
            adapter.as_dict() for adapter in cls.adapters() if not adapter.is_virtual()
        ]
        }

def product_serial():
    """获取系统序列号"""
    return read_bypass_failure("/sys/class/dmi/id/product_serial") or ""

def get_memory_free_mb():
    try:
        output = run_shell_cmd("free -m")
        lines = output.strip().split("\n")
        if len(lines) < 2:
            return 0
        mem_line = lines[1]
        parts = mem_line.split()
        if len(parts) < 2:
            return 0
        total_mem_mb = int(parts[1])
        return total_mem_mb
    except:
        return 0

if __name__ == "__main__":
    CPUs.initialize()
    Disks.initialize()
    Adapters.initialize()

    data = {}
    data.update(CPUs.as_dict())
    data.update({"memory": get_memory_free_mb()})
    data.update(Disks.as_disk())
    data.update(Adapters.as_dict())
    data.update({"product_serial": product_serial()})

    import json
    print(json.dumps(data))
