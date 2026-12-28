"""第 9 章算术实验。以无界整数模拟定宽二进制数，各接口的位宽由调用者给定。"""


def signed(v,n):
    return (v & ((1 << (n-1))-1)) - (v & (1 << (n-1)))


def prefix(x,y,n,cin=0):
    """返回低 n 位和、进位、每层的 (G,P) 表。低位列在前。"""
    bits = [((x&y)>>i & 1,(x^y)>>i & 1) for i in range(n)]
    steps = [bits]
    d = 1
    while d<n:
        s = bits.copy()
        for i in range(d,n):
            g,p = bits[i]
            h,q = bits[i-d]
            s[i] = (g | (p & h), p & q)
        bits = s
        steps.append(bits)
        d *= 2
    carries = [cin]+[g | (p & cin) for g,p in bits]
    z = sum((((x^y)>>i & 1) ^ c)<<i for i,c in enumerate(carries[:-1]))
    return z,carries[-1],steps


def booth(x,y,n):
    """n 位带符号乘法，按乘数三位一组取带符号系数，返回精确积及各项。"""
    x,y = signed(x,n), signed(y,n)
    terms = []
    for i in range(0,n,2):
        group = (y<<1)>>i & 7
        d = (group&1) + ((group>>1)&1) - 2*(group>>2)
        terms.append((group,d,d*x<<i))
    return sum(p for _,_,p in terms),terms


def divide(x,y,n,is_signed=True):
    """n 位，返回原始商、余数的位串和迭代步骤。"""
    mask = (1<<n)-1
    a,b = (signed(x,n),signed(y,n)) if is_signed else (x&mask,y&mask)
    if b==0:
        return mask,a&mask,[]
    if is_signed and a==-(1<<(n-1)) and b==-1:
        return a & mask,0,[]
    q,r = 0,0
    steps = []
    for i in reversed(range(n)):
        bit = abs(a)>>i & 1
        t = 2*r + bit
        u = int(t>=abs(b))
        r = t-u*abs(b)
        q = q*2+u
        steps.append((i,bit,t,u,r,q))
    if is_signed:
        if (a<0)!=(b<0):
            q = -q
        if a<0:
            r = -r
    return q&mask,r&mask,steps


def round_even(v,d):
    """非负整数 v 除以 2**d，按最邻近、正中取偶舍入。返回整数和 G、R、S 位。"""
    if v<0 or d<0:
        raise ValueError("只对大小作舍入，符号另行处理")
    keep = v >> d
    guard = (v>>(d-1))&1 if d else 0
    rnd = (v>>(d-2))&1 if d>=2 else 0
    sticky = int(bool(v & ((1<<max(0,d-2))-1)))
    up = guard & (rnd | sticky | (keep&1))
    return keep+up,(guard,rnd,sticky)


if __name__ == "__main__":
    z,c,steps = prefix(0x5b,0x27,8)
    for layer in steps:
        print(" ".join(str(g)+str(p) for g,p in reversed(layer)))
    print("和、进位",hex(z),c)
    print("Booth (-13)×23",booth(-13,23,8))
    print("位号 输入 试余 商位 余数 已有商")
    for row in divide(173,13,8,False)[2]:
        print(*row)
    for v in (132,140,133):
        print("舍入",v,round_even(v,3))
