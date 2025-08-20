import time
import serial

import logging.handlers
import traceback

###############################################
#               Logger Setting                #
###############################################
logger = logging.getLogger()
logger.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

log_fileHandler = logging.handlers.RotatingFileHandler(
    filename=f"./logs/light_control.log",
    maxBytes=1024000,
    backupCount=20,
    mode='a')

log_fileHandler.setFormatter(formatter)
logger.addHandler(log_fileHandler)

#======Serial Variable=======
#SERIAL_PATH_SPOT = "/dev/serial/by-path/pci-0000:00:14.0-usb-0:2:1.0-port0"
SERIAL_PATH_SPOT = "/dev/serial/by-path/pci-0000:00:14.0-usb-0:1:1.0-port0"
SERIAL_PATH_4CH = "/dev/serial/by-path/pci-0000:00:14.0-usb-0:1:1.0-port0"

BAUD_RATE = 19200
PARITY='N'
STOP_BITS=1
BYTE_SIZE=8
TIMEOUT=1
# 조명 밝기
BRIGHTNESS = 200
# 조명 체크 주기 = 5분
TIME_INTERVAL = 300
#============================

ser_spot = serial.Serial(port=SERIAL_PATH_SPOT, baudrate=BAUD_RATE, parity=PARITY, stopbits=STOP_BITS, bytesize=BYTE_SIZE, timeout=TIMEOUT)
ser_4ch = serial.Serial(port=SERIAL_PATH_4CH, baudrate=BAUD_RATE, parity=PARITY, stopbits=STOP_BITS, bytesize=BYTE_SIZE, timeout=TIMEOUT)

def read_brightness(ser, ch_num: int):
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
        else:
            logger.error(f"[Channel {ch_num}] 유효하지 않은 응답 수신: {response.hex()}")

    except Exception as e:
        logger.error(traceback.format_exc())
    return brightness

def light_control(ser, bright, ch_num:int):
    print(f'ch_num: {ch_num}')

    ch_list=[0, 16, 17, 18, 19]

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
        logger.error(traceback.format_exc())
    return True


if __name__ == '__main__':
    while True:
        logger.info("Start light check!")
        try:
            # 스팟 조명 상태 확인
            brightness_spot = read_brightness(ser_spot, 1)
            if brightness_spot != BRIGHTNESS:
                logger.info(f"Spot 조명 밝기 값: {brightness_spot}")
                light_control(ser_spot, BRIGHTNESS, 1)
                logger.info(f"Spot 조명 밝기 조정")

            else:
                logger.info(f"Spot 조명 밝기 값: {brightness_spot}")

            # 4CH 조명 상태 확인
            for i in range(1,5):
                brightness = read_brightness(ser_4ch, i)
                if brightness != BRIGHTNESS:
                    logger.info(f"chennel {i} 조명 밝기 값: {brightness}")
                    light_control(ser_4ch, BRIGHTNESS, i)
                    logger.info(f"4ch 조명 밝기 조정")
                    break

                else:
                    logger.info(f"chennel {i} 조명 밝기 값: {brightness}")

        except Exception as e:
            logger.error(traceback.format_exc())
            pass

        time.sleep(TIME_INTERVAL)




