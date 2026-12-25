import pyrealsense2 as rs

# 创建 RealSense 上下文
context = rs.context()

# 获取连接的设备数量
device_count = len(context.devices)

if device_count == 0:
    print("未找到任何 RealSense 设备！")
else:
    print(f"检测到 {device_count} 台 RealSense 设备:")
    for i, device in enumerate(context.devices):
        serial_number = device.get_info(rs.camera_info.serial_number)
        name = device.get_info(rs.camera_info.name)
        print(f"设备 {i}: 名称={name}, 序列号={serial_number}")
