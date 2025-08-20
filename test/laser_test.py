import time
import serial


def hex_to_int(data):
    #print(data)
    data_length = data[2]
    hex_distance = data[3:3+data_length]

    return int.from_bytes(hex_distance, byteorder='big')
try: 
    for i in range(10000):
        # 19200
        ser = serial.Serial(
            port="/dev/ttyS0",
            baudrate=19200,
            timeout=1,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE
        )

        req = b'\x01\x04\x00\x00\x00\x01\x31\xca'
        time.sleep(0.3)
        ser.write(req)
        result = ser.read(6)

        # test
        #print(list(result)) # 라인 상태가 불안정하면 noise로 0xFF가 읽히는 경우도 있음 b'\xff' == 255
        #for idx, i in enumerate(result):
        #    print(idx, i)
            #data_length = result[i]
            #hex_distance = result[3:3+data_length]
            #print(i, int.from_bytes(hex_distance, byteorder='big'))
        ### end ###

        distance = hex_to_int(result)
        #distance = int((hex_to_int(result))/10)
        print(f'Laser Distance: {distance/10}mm')

        ser.close()
except Exception as e:
    print(e)
    ser.close()
finally:
    ser.close()
