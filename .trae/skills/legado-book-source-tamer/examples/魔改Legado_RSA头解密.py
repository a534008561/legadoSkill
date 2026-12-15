#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
宝宝巴士(魔改Legado / io.legadoyyh1.app.release) 书源响应离线解密器

加密链路(逆向 com.bumptech.glide.e + io.legado.app.utils.EncryptHelper + StrResponse):
  1) 响应头 encryptKey = Base64( RSA私钥加密(AES_key) )
     App 侧用内置 RSA 公钥解密(e.s -> e.q)得到 AES_key 字符串
  2) 响应头 encryptType == "V2.5" -> EncryptHelper.decryptData(body, AES_key)
     否则                        -> e.p(body, AES_key)
     两者算法一致: AES/ECB/PKCS5Padding, key = AES_key.getBytes(), body = Base64

用法:
  python3 decrypt_sources.py --key-header 'RSA_HEADER_B64' --body 'BODY_B64' [-o out.json]
  python3 decrypt_sources.py --capture capture.json            # {"encryptKey":..,"encryptType":..,"body":..}
  python3 decrypt_sources.py --selftest                         # 用内置样例验证算法
"""
import argparse, base64, json, sys

# 硬编码在 com.bumptech.glide.e.q() 中的 RSA 公钥 (X509 DER base64)
RSA_PUB_B64 = (
    "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCOTz9KHYYoG+hBG7R2lN98CDxW4D9WCT60hYxeTx"
    "vGrBGZzLL2euNj9pIaY27/+6WX1a7yGrDad6fUm1hgyt6unlV+p7axneBbaesvqAUnaVQqcot2+P5S"
    "QgKJsP7QZjZYhVPRsQgkeaCbb1OYfMc3RO8L4AHqTUK3LmTwUB7fCQIDAQAB"
)

from Crypto.PublicKey import RSA
from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.Util.Padding import unpad

PUB = RSA.import_key(base64.b64decode(RSA_PUB_B64))


def rsa_pub_decrypt(b64_cipher: str, pubkey=None) -> bytes:
    """等价于 Java: new String(q(Base64.decode(header,2)), UTF-8)
    注: 服务端用私钥加密(c=m^d), 客户端用公钥恢复(m=c^e), 即 Java 公钥 DECRYPT_MODE"""
    pub = pubkey or PUB
    raw = base64.b64decode(b64_cipher)
    k = pub.size_in_bytes()  # 128
    out = bytearray()
    # q() 按 128 字节分块 doFinal
    for i in range(0, len(raw), k):
        block = raw[i:i + k]
        c = int.from_bytes(block, "big")
        m = pow(c, pub.e, pub.n)
        em = m.to_bytes(k, "big")
        # Java Cipher(DECRYPT_MODE, publicKey, PKCS1Padding) 期望 0x00 0x02 PS 0x00 M
        # 兼容 0x00 0x01 (签名型)
        idx = -1
        if len(em) > 2 and em[0] == 0 and em[1] in (1, 2):
            if em[1] == 2:
                # PS 至少 8 字节非零, 遇 0x00 分隔
                j = 2
                while j < len(em) and em[j] != 0:
                    j += 1
                if j < len(em):
                    idx = j
            else:
                j = 2
                while j < len(em) and em[j] == 0xFF:
                    j += 1
                if j < len(em) and em[j] == 0:
                    idx = j
        if idx < 0:
            out += em.lstrip(b"\x00")
        else:
            out += em[idx + 1:]
    return bytes(out)


def aes_ecb_decrypt(body_b64: str, key: str) -> bytes:
    """等价于 e.p / EncryptHelper.decryptAES: AES/ECB/PKCS5Padding, key=key.getBytes()"""
    data = base64.b64decode(body_b64)
    kb = key.encode("utf-8")
    cipher = AES.new(kb, AES.MODE_ECB)
    dec = cipher.decrypt(data)
    try:
        return unpad(dec, AES.block_size)
    except ValueError:
        # 有些服务端 body 已去 padding
        return dec


def decrypt(encrypt_key_header: str, body: str, encrypt_type: str = "") -> str:
    key = rsa_pub_decrypt(encrypt_key_header).decode("utf-8", "replace")
    plain = aes_ecb_decrypt(body, key)
    return plain.decode("utf-8", "replace"), key


def try_json(s: str):
    s2 = s.strip()
    if s2.startswith("\ufeff"):
        s2 = s2[1:]
    try:
        return json.loads(s2)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-header", help="encryptKey 响应头值(Base64 RSA密文)")
    ap.add_argument("--body", help="响应体(Base64 AES密文)")
    ap.add_argument("--encrypt-type", default="", help="encryptType 响应头(V2.5 或其他)")
    ap.add_argument("--capture", help="JSON 文件: {encryptKey, encryptType, body}")
    ap.add_argument("-o", "--out", help="明文输出文件")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        # 验证 RSA 私钥加密->公钥解密(App真实逻辑: 服务端私钥加密, 客户端公钥解密)
        from Crypto.PublicKey import RSA as R
        from Crypto.Util.Padding import pad as pkcs_pad
        k = R.generate(1024)
        msg = b"1234567890abcdef"
        em = pkcs_pad(msg, 128)  # PKCS7 近似; 真实用 0x00 0x02 PS 0x00 M
        em = b"\x00\x02" + b"\xaa" * (128 - len(msg) - 3) + b"\x00" + msg
        ct_int = pow(int.from_bytes(em, "big"), k.d, k.n)
        ct_b64 = base64.b64encode(ct_int.to_bytes(128, "big")).decode()
        got = rsa_pub_decrypt(ct_b64, pubkey=k.publickey())
        print("RSA selftest:", "OK" if got == msg else "FAIL", got)
        # AES selftest
        from Crypto.Util.Padding import pad
        raw = '{"bookSourceName":"测试"}'.encode()
        e = AES.new(msg, AES.MODE_ECB).encrypt(pad(raw, 16))
        back = aes_ecb_decrypt(base64.b64encode(e).decode(), msg.decode())
        print("AES selftest:", "OK" if back == raw else "FAIL")
        return

    if a.capture:
        with open(a.capture, "r", encoding="utf-8") as f:
            cap = json.load(f)
        # 兼容 ProxyPin 导出格式
        ek = cap.get("encryptKey") or cap.get("encrypt_key") or cap.get("key")
        et = cap.get("encryptType") or cap.get("encrypt_type") or ""
        body = cap.get("body") or cap.get("responseBody") or cap.get("data")
    else:
        if not a.key_header or not a.body:
            ap.error("需要 --key-header 与 --body，或 --capture")
        ek, et, body = a.key_header, a.encrypt_type, a.body

    if not ek or not body:
        print("缺少 encryptKey 或 body", file=sys.stderr)
        sys.exit(2)

    plain, key = decrypt(ek, body, et)
    print(f"[*] 还原 AES key: {key!r}  (encryptType={et})")
    obj = try_json(plain)
    if obj is not None:
        print(f"[+] 解密成功: 合法 JSON ({len(plain)} 字节)")
        if isinstance(obj, list):
            print(f"    数组 {len(obj)} 项; 首项 bookSourceName={obj[0].get('bookSourceName') if obj else ''}")
    else:
        print(f"[?] 解密得到文本 ({len(plain)} 字节), 非标准JSON, 前300字:\n{plain[:300]}")
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(plain)
        print(f"[+] 已写入 {a.out}")


if __name__ == "__main__":
    main()
