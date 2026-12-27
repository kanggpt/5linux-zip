5Linux Zip 0.6.0
https://www.5linux.com/zip/
admin@5linux.com

From the download folder, run
/usr/bin/python3 -I ./5linux-zip_0.6.0.pyz

Uses system Python 3.10 or newer. The desktop interface uses python3-gi,
gir1.2-gtk-3.0 and librsvg2-common. The batch mode uses only Python.
Choose System, English or 简体中文 in the top bar. Use --lang en or
--lang zh for a one-time override. Use --help for command-line options.

从下载目录运行上述命令，无需管理员权限。顶部可选择跟随系统、English 或简体中文。
命令行临时指定中文可加 --lang zh。默认将每个项目单独打包，保留原件。

Select Extract ZIPs to unpack multiple ordinary ZIP files. Each ZIP
gets a separate directory. The command line accepts --batch --extract.
Only Store and Deflate ZIP files without passwords or links are supported.

切换到「解压」，添加一个或多个 ZIP，选择保存位置后点击「开始解压」。
每个 ZIP 独立解压，重名自动编号。解压暂不支持传统密码 ZIP、分卷、链接或其他格式。

Before creating a ZIP, the app checks the selected files locally for common
private key names and possible credentials in plain text. If prompted, skip
the item, exclude all flagged files, or confirm inclusion for this ZIP only.
Batch packing stops the affected item by default. Use --exclude-sensitive
with --batch to omit flagged files. Preflight with --check before sharing.
These checks may miss credentials. No OCR or nested archive inspection.

预检和正式压缩都会在本机检查常见私钥文件、敏感配置和明文凭据。
可以跳过该项、排除标记文件后打包，或二次确认后仅本次保留。
规则可能误报、漏报，不识别图片文字或嵌套压缩包里的内容。请在分享前复核。

Encrypt / Decrypt requires python3-cryptography. Protect a ZIP up to 64 MiB
as a new .5lz file. Decrypt restores a new ZIP. Keep originals separately.
Choose First Open Protection for a 1–168 hour deadline or a 1-minute trial.
Time starts when the copy is created. Successful decryption and saving
records the first open for this profile. Later decryption still requires
the passphrase. Clearing local state or switching devices resets recognition.
The restored ZIP remains available. Changing the clock or using a modified
client can bypass the deadline. This offline feature is not a recall system.
Send only the .5lz and share the passphrase separately. A recipient needs
5Linux Zip 0.6.0. Back up the original ZIP. No password recovery.

「加密 / 解密」需要 python3-cryptography。每次选择一个不超过 64 MiB 的 ZIP，
设置 12 至 256 个字符的独立密码。只发送 .5lz 副本，密码通过其他渠道告知。
收件人使用 5Linux Zip 0.6.0 解密。忘记密码无法找回，请保留原 ZIP。
首次打开保护从副本生成时起计时，可选 1 至 168 小时或 1 分钟试用。
首次成功解密并保存 ZIP 后，本账户下再次解密不再限时，仍需密码。
换设备或清除本地记录后会重新检查期限。已保存的 ZIP 可长期使用。
本功能完全离线，修改时钟或客户端可绕过时间检查，无法撤回已解密内容。
