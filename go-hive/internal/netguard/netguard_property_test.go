package netguard

import (
	"context"
	"net"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

var propSpecialV4 = []string{
	"0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
	"172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24", "192.168.0.0/16", "198.18.0.0/15",
	"198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4",
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-12（PDF/抓取 SSRF：私网与重定向目标绕过）
// 推导——对整个 IPv4 空间随机取样并逐一敲击每个特殊用途网段的边界：IsInternalIP 必须
// 恰好在地址落入特殊网段时为真，网段首尾为真、紧邻外侧地址为假；字面 IP 主机的
// BlockReason 判定必须与 IsInternalIP 完全一致。
func TestPropertyInternalIPClassificationMatchesSpecialRanges(t *testing.T) {
	policy := Policy{}
	proptest.ForAll(t, func(g *proptest.Gen) {
		var ip net.IP
		switch g.IntRange(0, 2) {
		case 0:
			ip = net.IPv4(byte(g.IntRange(0, 255)), byte(g.IntRange(0, 255)), byte(g.IntRange(0, 255)), byte(g.IntRange(0, 255)))
		case 1:
			cidr := propSpecialV4[g.IntRange(0, len(propSpecialV4)-1)]
			_, network, _ := net.ParseCIDR(cidr)
			ones, bits := network.Mask.Size()
			size := uint64(1) << uint(bits-ones)
			offset := uint64(0)
			switch g.IntRange(0, 3) {
			case 0:
				offset = 0
			case 1:
				offset = size - 1
			case 2:
				offset = size / 2
			case 3:
				offset = uint64(g.IntRange(0, int(size-1)))
			}
			ip = addIP(network.IP, int64(offset))
		default:
			raw := make([]byte, 16)
			for i := range raw {
				raw[i] = byte(g.IntRange(0, 255))
			}
			ip = net.IP(raw)
		}
		want := propInternal(ip)
		if got := IsInternalIP(ip); got != want {
			g.Fatalf("IsInternalIP(%s) = %v, want %v", ip, got, want)
		}
		host := ip.String()
		if strings.Count(host, ":") > 0 {
			host = "[" + host + "]"
		}
		reason := policy.BlockReason(context.Background(), "http://"+host+"/")
		if (reason != "") != want {
			g.Fatalf("BlockReason(%s) = %q, want blocked=%v", host, reason, want)
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-12 推导的边界面——每个特殊网段的首尾地址
// 都是内网，而紧邻网段外侧的地址（若不属于其它特殊网段）必须是公网，防止掩码错一位。
func TestPropertyInternalIPBoundariesAreExact(t *testing.T) {
	for _, cidr := range propSpecialV4 {
		_, network, err := net.ParseCIDR(cidr)
		if err != nil {
			t.Fatalf("parse %s: %v", cidr, err)
		}
		ones, bits := network.Mask.Size()
		size := uint64(1) << uint(bits-ones)
		first := addIP(network.IP, 0)
		last := addIP(network.IP, int64(size-1))
		if !IsInternalIP(first) || !IsInternalIP(last) {
			t.Fatalf("%s: first=%v last=%v, want both internal", cidr, IsInternalIP(first), IsInternalIP(last))
		}
		for _, outside := range []net.IP{addIP(network.IP, -1), addIP(network.IP, int64(size))} {
			if outside == nil || !propSpecialOnly(outside, cidr) {
				continue
			}
			if IsInternalIP(outside) {
				t.Fatalf("%s: neighbour %s classified internal", cidr, outside)
			}
		}
	}
}

func propInternal(ip net.IP) bool {
	if ip == nil {
		return true
	}
	if ip.IsLoopback() || ip.IsPrivate() || ip.IsUnspecified() || ip.IsMulticast() ||
		ip.IsLinkLocalUnicast() || ip.IsLinkLocalMulticast() || ip.IsInterfaceLocalMulticast() {
		return true
	}
	if v4 := ip.To4(); v4 != nil {
		for _, cidr := range propSpecialV4 {
			_, network, _ := net.ParseCIDR(cidr)
			if network.Contains(v4) {
				return true
			}
		}
		return false
	}
	if v6 := ip.To16(); v6 != nil {
		_, nat64, _ := net.ParseCIDR("64:ff9b:1::/48")
		return nat64.Contains(v6)
	}
	return false
}

func propSpecialOnly(ip net.IP, except string) bool {
	for _, cidr := range propSpecialV4 {
		if cidr == except {
			continue
		}
		_, network, _ := net.ParseCIDR(cidr)
		if network.Contains(ip) {
			return false
		}
	}
	return true
}

func addIP(base net.IP, offset int64) net.IP {
	v4 := base.To4()
	if v4 == nil {
		return nil
	}
	value := uint64(v4[0])<<24 | uint64(v4[1])<<16 | uint64(v4[2])<<8 | uint64(v4[3])
	if offset < 0 {
		if value < uint64(-offset) {
			return nil
		}
		value -= uint64(-offset)
	} else {
		value += uint64(offset)
	}
	if value > 0xFFFFFFFF {
		return nil
	}
	return net.IPv4(byte(value>>24), byte(value>>16), byte(value>>8), byte(value))
}
