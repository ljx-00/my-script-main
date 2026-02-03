#!/usr/bin/python2
# -*- coding: utf-8 -*-
import os
import glob
import socket
import struct
import subprocess


def read_text(f):
    with open(f) as fp:
        return fp.read()

def read_bypass_failure(f):
    try:
        return read_text(f).strip()
    except:
        pass
    
    return None

def read_text_line_by_line(f):
    with open(f) as fp:
        for line in fp:
            yield line

def read_key_value(f, sp="="):
    for line in read_text_line_by_line(f):
        yield line.strip().split(sp)

class CPUs:

    __cpus = {}
    
    class CPU:
        def __init__(self, model_name, physical_id, **kw):
            self.model_name = model_name
            self.physical_id = physical_id
            self.cpus = 1
            
        def inc(self):
            self.cpus = self.cpus + 1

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
            if not line:  # 去掉空行
                continue
            k, v = line.split(":")
            k = k.strip()  # 里面有\t
            k = k.replace(" ", "_")
            if k in _map:
                cls.create_cpu(cls.CPU(**_map))
                _map.clear()
                
            _map[k] = v
            
        cls.create_cpu(cls.CPU(**_map))
            
    @classmethod
    def create_cpu(cls, cpu):
        if cpu.physical_id in cls.__cpus:
            cls.__cpus[cpu.physical_id].inc()
            return
            
        cls.__cpus[cpu.physical_id] = cpu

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

def parse_dd_output(text):
    lines = text.split("\n")
    last_line = lines[-1].split(",")

def times_by_dd_cmd(name):
    """随机读测试读性能"""
    path = "/dev/{}".format(name)
    if not os.path.exists(path):
        return
    
    rnd = get_randint()
    # CalledProcessError.
    cmd = "dd if={} of=/dev/null bs=512 count=1 skip={}".format(path, rnd)
    import subprocess # pylint: disable=import-outside-toplevel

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
    dd = DDParser(ret[1])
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
            size = size.strip()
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
    return subprocess.check_output(cmd, shell=True)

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
                return int(speed)

            return speed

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
    return read_bypass_failure("/sys/class/dmi/id/product_serial").strip()


class DMIMemory:
    """从dmidecode获取所有的内存信息，无论有没有"""

    __content = None  # 保存dmidecode的原始数据
    __memory_modules = []  # 每个Memory类的实例，后续的操作通过它来

    class Memory:
        """代表一个内存插槽，不管有没有插内存"""
        def __init__(self):
            self.data = {}

        @property
        def size(self):
            """获取内存条大小，单位为MB，没插内存的用0表示"""
            if not "Size" in self.data:
                return 0

            elements = self.data["Size"].split()
            size = elements[0].strip()

            if not size.isdigit():
                return 0

            metric = elements[1].strip()  # 单位
            # 目前只看到有MB/GB，还没有足够的信息看其它情况
            metric = metric if metric == "B" else metric.rstrip("B")
            return _size("{}{}".format(size, metric))

    @classmethod
    def new_memory(cls):
        memory = cls.Memory()
        cls.__memory_modules.append(memory)
        return memory

    @classmethod
    def initialize(cls, cmd="dmidecode -t memory"):
        cls.__content = run_shell_cmd(cmd)
        cls.__memory_modules = []

        lines = cls.__content.split("\n")

        # skip the lines that is not relative to memory details
        index = 0
        for line in lines:
            index += 1
            line = line.strip()
            if line == "Memory Device":
                break

        memory = cls.new_memory()
        for line in lines[index:]:
            # we reached the line reprsenting a new memory modula
            if line == "Memory Device":
                memory = cls.new_memory()
                continue

            line = line.strip()
            elements = line.split(":")
            if len(elements) < 2:
                continue
            memory.data[elements[0]] = elements[1]

    @classmethod
    def memory_modules(cls):
        return cls.__memory_modules

    @classmethod
    def total_size(cls):
        return sum(mem.size for mem in cls.memory_modules())


# 将如10G这种转成字节
def _size_B(metric):
    return float(metric)

def _size_K(metric):
    return _size_B(metric) * 1024

def _size_M(metric):
    return _size_K(metric) * 1024

def _size_G(metric):
    return _size_M(metric) * 1024

def _size(data):
    _m = data[-1]
    return globals()["_size_{}".format(_m)](data[:-1])

def lsmem():
    cmd = "lsmem --summary"
    txt = run_shell_cmd(cmd)
    lines = txt.split("\n")
    size = lines[1].split(":")[-1].strip()
    
    return _size(size)  # byte


if __name__ == "__main__":
    CPUs.initialize()
    Disks.initialize()
    Adapters.initialize()
    DMIMemory.initialize()

    data = {}
    data.update(CPUs.as_dict())
    data.update({"memory": int(max(DMIMemory.total_size(), lsmem()) / 1024 / 1024)})
    data.update(Disks.as_disk())
    data.update(Adapters.as_dict())
    data.update({"product_serial": product_serial()})

    import json
    print(json.dumps(data))




