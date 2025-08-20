import time
import serial
import argparse

#======Serial Variable=======
# SERIAL_PATH = "/dev/serial/by-path/pci-0000:00:14.0-usb-0:2:1.0-port0"
#SERIAL_PATH = "/dev/ttyUSB0"
SERIAL_PATH = "/dev/serial/by-path/pci-0000:00:14.0-usb-0:1:1.0-port0"
BAUD_RATE = 19200
PARITY='N'
STOP_BITS=1
BYTE_SIZE=8
TIMEOUT=1
#============================

ser = serial.Serial(port=SERIAL_PATH, baudrate=BAUD_RATE, parity=PARITY, stopbits=STOP_BITS, bytesize=BYTE_SIZE, timeout=TIMEOUT)


def read_brightness(ch_num: int):
    global ser
    command_list = [0x00, 0x20, 0x21, 0x22, 0x23] 
    if ch_num == 0:
        print("Channel range: 1~4 // not 0")
        return

    try:
        START = (0x05).to_bytes(1, 'big')
        CMD = (command_list[ch_num]).to_bytes(1, 'big')
        DATA = (0x00).to_bytes(1, 'big')
        CHECKSUM = ((command_list[ch_num] + 0x00) & 0xFF).to_bytes(1, 'big')

        ser.reset_input_buffer()  # 응답 충돌 방지
        ser.write(START + CMD + DATA + CHECKSUM)

        # 응답 데이터 읽기 (일반적으로 1 byte 반환 예상, 장비 따라 다를 수 있음)
        response = ser.read(3)  # [0x02, 밝기값, 0x03]
        if len(response) == 3 and response[0] == 0x02 and response[2] == 0x03:
            brightness = response[1]
            print(f"[Channel {ch_num}] 현재 출력량: {brightness}")
        else:
            print(f"[Channel {ch_num}] 유효하지 않은 응답 수신: {response.hex()}")

    except Exception as e:
        print(f"에러 발생: {e}")

def light_control(args, ch_num:int):
    global ser
    print(f'ch_num: {ch_num}')

    ch_list=[0, 16, 17, 18, 19]
    bright = int(args.brightness)

    if(ch_num == 0):
        print("Channel range : 1~4 // not 0 ")
    try:
        START=(5 & 0xFF).to_bytes(1, byteorder='big')
        CH_NUM=(ch_list[ch_num] & 0xFF).to_bytes(1, byteorder='big')
        BLIGHT=(bright & 0xFF).to_bytes(1, byteorder='big')
        CHK_SUM=(ch_list[ch_num] + bright & 0xFF).to_bytes(1, byteorder='big')
    
        ser.write(START)
        ser.write(CH_NUM)
        ser.write(BLIGHT)
        ser.write(CHK_SUM)      

    except Exception as e:
        print(e)

    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--brightness', help='adjustment led brightness', required=False)
    parser.add_argument('--read', action='store_true', help='read current brightness')
    args = parser.parse_args()

    if args.read:
        for i in range(1,5):
            read_brightness(i)
    elif args.brightness:
        for i in range(1,5):
            light_control(args, i)
    else:
        print("옵션 필요: --brightness [value] 또는 --read")
    


# print(light_control(ser,1,30))
# time.sleep(1)
# print(light_control(ser,1,0))
# time.sleep(1)
# print(light_control(ser,1,100))
# time.sleep(1)
# print(light_control(ser,1,0))
# time.sleep(1)
# print(light_control(ser,1,240))
# 
# 
# #for i in range(500):
# while True:
#     for i in range(0,50):
#         light_control(ser,1,i*5)
#         time.sleep(0.02)
#    
#     for i in range(0,50):
#         light_control(ser,1,255-i*5)
#         time.sleep(0.02)
#     print(i)



# turn_on = [b"\x05", b"\x10", b'\xF0', b'\x00']
# turn_off = [b'\x05', b'\x10', b'\x00', b'\x10']
# 
# rqt_status = [b'\x05', b'\x14', b'\x00', b'\x14']
# remote_on = [b'\x05', b'\x29', b'\x01', b'\x2A']
# 
# try:
#     result = ser.write(b''.join(turn_off))
#     print(result)
#     time.sleep(2)
#     result = ser.write(b''.join(turn_on))
#     print(result)
# except Exception as e:
#     print(f"Error {e}")
#     port.close()

