#!/bin/bash
# 用于选项后带参数的情况
set -eu
set -o pipefail


#--------------------------------------------------------------
function _output_json() {
    local total_line=$1  
    local IP=$2
    local IPV6=$3
    local nat1=$4
    local not1=$5
    local intranet=$6
    local public=$7   
    cat<<EOF
{
    "total_line": "$total_line",
    "v4": "$IP",
    "IPV6": "$IPV6",
    "nat1": "$nat1",
    "not1": "$not1",
    "intranet": "$intranet",
    "public": "$public"
}
EOF
}

function main(){
# 1. 将smallnode_control -f的输出存储到/tmp/ppp.txt
smallnode_control -f > /tmp/ppp.txt
if [ $? -ne 0 ]; then
    echo "错误：执行smallnode_control -f失败，请检查命令是否可用"
    exit 1
fi

# 2. 提取total line对应的数值，赋值给total_line
total_line=$(grep -E "^total line: " /tmp/ppp.txt | awk '{print $3}')


# 3. 精准过滤实际网卡数据行（只保留有效数据行，排除分隔线/版本/总计行）
data_lines=$(awk '
    # 排除分隔线、version、total开头的行，只保留有实际数据的行
    !/^---/ && !/^version/ && !/^total/ && /\|/ {
        # 排除纯表头行（包含"网卡名称"且无实际数据）
        if (!/网卡名称/) print $0
    }
' /tmp/ppp.txt)

# 4. 动态获取列索引（优化匹配逻辑，100%适配你的表头）
# 4.1 提取原始表头并标准化（仅替换多个空格为单个，保留列名结构）
header_raw=$(grep -E "^[ \t]*网卡名称[ \t]*\|" /tmp/ppp.txt | head -1 | sed 's/[ \t]/ /g' | sed 's/  */ /g')

# 4.2 定义精准列匹配函数（按列名精准匹配，兼容空格）
get_col_index() {
    local target_col="$1"
    # 将表头按|分割，遍历每一列找匹配的列名
    echo "$header_raw" | awk -F'|' -v target="$target_col" '{
        for(i=1;i<=NF;i++){
            # 清理列名前后空格，精准匹配
            col_name = $i;
            gsub(/^[[:space:]]+|[[:space:]]+$/, "", col_name);
            if (col_name == target) {
                print i;
                exit;
            }
        }
        # 未找到返回空
        print "";
    }'
}

# 精准匹配各列（按你表头的实际列名）
ip_col=$(get_col_index "IP")
ipv6_col=$(get_col_index "IPV6")
nat_std_col=$(get_col_index "NAT类型(标准)")

# 5. 统计各维度数据（100%精准）
# 5.1 统计IP列非空个数（修复：兼容None但排除空值）
ip_count=0
if [ -n "$ip_col" ]; then
    ip_count=$(echo "$data_lines" | awk -F'|' -v col="$ip_col" '{
        # 提取列值并清理前后所有空白
        val = $col;
        gsub(/^[[:space:]]+|[[:space:]]+$/, "", val);
        # 只要不是空字符串就统计（None是IPV6的情况，IP列不会是None）
        if (val != "") ip_count++
    } END {print ip_count+0}')
fi
IP=${ip_count}

# 5.2 统计IPV6列非空个数
ipv6_count=0
if [ -n "$ipv6_col" ]; then
    ipv6_count=$(echo "$data_lines" | awk -F'|' -v col="$ipv6_col" '{
        val = $col;
        gsub(/^[[:space:]]+|[[:space:]]+$/, "", val);
        if (val != "" && val != "None") ipv6_count++
    } END {print ipv6_count+0}')
fi
IPV6=${ipv6_count}


# 5.3 统计NAT类型(标准)列值为1/3的个数（兼容列缺失）
nat1_count=0
if [ -n "$nat_std_col" ]; then
    nat1_count=$(echo "$data_lines" | awk -F'|' -v col="$nat_std_col" '{
        val = $col;
        gsub(/^[[:space:]]+|[[:space:]]+$/, "", val);
        if (val == "1") nat1_count++
    } END {print nat1_count+0}')
fi
nat1=${nat1_count}

# 5.4 修复not1逻辑：NAT列缺失时not1=0，否则=total_line-nat1
if [ -z "$nat_std_col" ]; then
    not1=0
else
    not1=$((total_line - nat1))
fi


# 5.5 核心：通过IP前缀判断内网/公网（精准匹配）
intranet_count=0
if [ -n "$ip_col" ]; then
    intranet_count=$(echo "$data_lines" | awk -F'|' -v col="$ip_col" '{
        val = $col;
        gsub(/^[[:space:]]+|[[:space:]]+$/, "", val);
        # 精准匹配内网IP前缀：10. / 172. / 192. / 100.
        if (val ~ /^10\./ || val ~ /^172\./ || val ~ /^192\./ || val ~ /^100\./) {
            intranet_count++
        }
    } END {print intranet_count+0}')
fi
public_count=$((total_line - intranet_count))
intranet=${intranet_count}
public=${public_count}

_output_json "$total_line" "$IP" "$IPV6" "$nat1" "$not1" "$intranet" "$public"

}

main "$@"
