#!/usr/bin/python3
import os
import sys
import json
import time
import datetime
from datetime import timedelta
import traceback
import logging.handlers
import numpy as np
import cv2
import glob
import pandas as pd
import pika
import boto3
import serial
from botocore.client import Config
os.environ['GENICAM_GENTL64_PATH'] = '/opt/ids-peak_2.9.0.0-48_amd64/lib/ids/cti/'

from ids_peak import ids_peak as peak
from ids_peak_ipl import ids_peak_ipl


###############################################
#               Logger Setting                #
###############################################
logger = logging.getLogger()
logger.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

log_fileHandler = logging.handlers.RotatingFileHandler(
    filename=f"./logs/gseps.log",
    maxBytes=1024000,
    backupCount=20,
    mode='a')

log_fileHandler.setFormatter(formatter)
logger.addHandler(log_fileHandler)
logging.getLogger("pika").setLevel(logging.WARNING)
###############################################
#                   Config                    #
###############################################
with open('./acquisition_config.json', 'r') as f:
    info = json.load(f)

LASER_SAVE_PATH = info['laser_save_path']
LASER_DEVICE_PATH = info['laser_device_path']
MINIO_BUCKET    = 'gseps-daily'
MINIO_URL       = info['minio_url']
MINIO_ACC_KEY   = info['minio_access_key']
MINIO_SCR_KEY   = info['minio_secret_key']
MINIO_REGION    = info['minio_region_name']

S3_BUCKET_KEY = info['BucketKey']

sdt_minio = boto3.client('s3',
                  endpoint_url=MINIO_URL,
                  aws_access_key_id=MINIO_ACC_KEY,
                  aws_secret_access_key=MINIO_SCR_KEY,
                  config=Config(signature_version='s3v4'),
                  region_name='us-east-1')

laser_flag = 0

###############################################
#              Camera Variable                #
###############################################

class Publisher:
    def __init__(self):
        self.__url = info['amqp_url']
        self.__port = info['amqp_port']
        self.__vhost = info['amqp_vhost']
        self.__cred = pika.PlainCredentials(info['amqp_id'], info['amqp_pw'])
        self.__queue = info['amqp_queue']
        self.__ReadyQ = info['amqp_ReadyQ']
        self.__LaserQ = info['amqp_LaserQ']

    def check_server_state(self):
        conn = pika.BlockingConnection(pika.ConnectionParameters(self.__url,
                                                                 self.__port,
                                                                 self.__vhost,
                                                                 self.__cred))
        chan = conn.channel()
        method, properties, body = chan.basic_get(queue=self.__ReadyQ,
                                                  auto_ack=True)
        #logger.info(f'__ReadyQ method: {method}')

        if method:
            chan.queue_purge(queue=self.__ReadyQ)
            conn.close()
            return True

        conn.close()
        return False


    def pub_laser(self, body):
        try:
            conn = pika.BlockingConnection(pika.ConnectionParameters(self.__url,
                                                                     self.__port,
                                                                     self.__vhost,
                                                                     self.__cred))
            chan = conn.channel()
            chan.basic_publish(exchange='',
                               routing_key=self.__LaserQ,
                               body=json.dumps(body))
            conn.close()
            return
        except Exception as e:
            # add error alarm
            logger.error(traceback.format_exc())


    def pub(self, body: dict):
        try:
            conn = pika.BlockingConnection(pika.ConnectionParameters(self.__url,
                                                                     self.__port,
                                                                     self.__vhost,
                                                                     self.__cred))
            chan = conn.channel()
            logger.info('========== publish!!!!!!!!!!!!')
            chan.basic_publish(exchange='',
                               routing_key=self.__queue,
                               body=json.dumps(body))
            conn.close()
            return
        except Exception as e:
            # add error alarm
            logger.error(traceback.format_exc())


def open_camera():
    try:
        # Create instance of the device manager
        device_manager = peak.DeviceManager.Instance()

        # Update the device manager
        device_manager.Update()

        # Return if no device was found
        if device_manager.Devices().empty():
            return False

        # open the first openable device in the device manager's device list
        device_count = device_manager.Devices().size()
        m_device_list = [] 
        m_node_map_remote_device_list = []
        for i in range(device_count):
            if device_manager.Devices()[i].IsOpenable():
                logger.info(f'cam{i} is openable:')
                m_device = device_manager.Devices()[i].OpenDevice(peak.DeviceAccessType_Control)
                m_node_map_remote_device = m_device.RemoteDevice().NodeMaps()[0]
                m_device_list.append(m_device)
                m_node_map_remote_device_list.append(m_node_map_remote_device)

                # 카메라 해상도 확인
                #width_node = m_node_map_remote_device.FindNode('Width')
                #height_node = m_node_map_remote_device.FindNode('Height')
                #logger.info(dir(width_node))
                #width = width_node.Value()
                #height = height_node.Value()
                #logger.info(f'#{i} device(w, h): {width}, {height}')
                #if width == 4504:
                    #width_node.SetValue(4512)
                    #height_node.SetValue(4512)
                    #width_2 = width_node.Value()
                    #height_2 = height_node.Value()
                    #logger.info(f'Change #{i} device(w, h): {width_2}, {height_2}')
        

        return m_device_list, m_node_map_remote_device_list

    except Exception as e:
        print(e)
        logger.error(traceback.format_exc())

        return False


def set_camera_parameters(m_node_map_remote_device_list):
    try:
        cam_1_exp_time_target = 9998.054054054053 #10.01
        cam_2_exp_time_target = 5016.918918918919 #5.01
        white_bal_target = "Continuous"
        
        # cam_1_red = 1.609375
        # cam_1_green = 1.0
        # cam_1_blue = 2.75
        # cam_2_red = 2.0234375
        # cam_2_green = 1.0
        # cam_2_blue = 2.8046875

        # cam1 Exposure time setting
        m_node_map_remote_device_list[0].FindNode("ExposureTime").SetValue(cam_1_exp_time_target)
        cam_1_exp_time_status = m_node_map_remote_device_list[0].FindNode("ExposureTime").Value()
        logger.info(f"cam_1_exp_time_status: {cam_1_exp_time_status}")

        # cam2 Exposure time setting
        m_node_map_remote_device_list[1].FindNode("ExposureTime").SetValue(cam_2_exp_time_target)
        cam_2_exp_time_status = m_node_map_remote_device_list[1].FindNode("ExposureTime").Value()
        logger.info(f"cam_2_exp_time_status: {cam_2_exp_time_status}")

        # White Balance auto setting
        for idx, device in enumerate(m_node_map_remote_device_list):
            device.FindNode("BalanceWhiteAuto").SetCurrentEntry(white_bal_target)
            value = device.FindNode("BalanceWhiteAuto").CurrentEntry().SymbolicValue()
            logger.info(f"Cam {idx+1} White Balance auto: {value}")

        # # cam1 White Balance setting
        # m_node_map_remote_device_list[0].FindNode("GainSelector").SetCurrentEntry("DigitalRed")
        # logger.info(f'Cam1 White Balance state (Red) = {m_node_map_remote_device_list[0].FindNode("Gain").Value()}')
        # m_node_map_remote_device_list[0].FindNode("Gain").SetValue(cam_1_red)
        # m_node_map_remote_device_list[0].FindNode("GainSelector").SetCurrentEntry("DigitalGreen")
        # logger.info(f'Cam1 White Balance state (Green) = {m_node_map_remote_device_list[0].FindNode("Gain").Value()}')
        # m_node_map_remote_device_list[0].FindNode("Gain").SetValue(cam_1_green)
        # m_node_map_remote_device_list[0].FindNode("GainSelector").SetCurrentEntry("DigitalBlue")
        # logger.info(f'Cam1 White Balance state (Blue) = {m_node_map_remote_device_list[0].FindNode("Gain").Value()}')
        # m_node_map_remote_device_list[0].FindNode("Gain").SetValue(cam_1_blue)

        # # cam2 White Balance setting
        # m_node_map_remote_device_list[1].FindNode("GainSelector").SetCurrentEntry("DigitalRed")
        # logger.info(f'Cam2 White Balance state (Red) = {m_node_map_remote_device_list[1].FindNode("Gain").Value()}')
        # m_node_map_remote_device_list[1].FindNode("Gain").SetValue(cam_2_red)
        # m_node_map_remote_device_list[1].FindNode("GainSelector").SetCurrentEntry("DigitalGreen")
        # logger.info(f'Cam2 White Balance state (Green) = {m_node_map_remote_device_list[1].FindNode("Gain").Value()}')
        # m_node_map_remote_device_list[1].FindNode("Gain").SetValue(cam_2_green)
        # m_node_map_remote_device_list[1].FindNode("GainSelector").SetCurrentEntry("DigitalBlue")
        # logger.info(f'Cam2 White Balance state (Blue) = {m_node_map_remote_device_list[1].FindNode("Gain").Value()}')
        # m_node_map_remote_device_list[1].FindNode("Gain").SetValue(cam_2_blue)

    except Exception as e:
        logger.error(traceback.format_exc())

def prepare_acquisition(m_device_list):
    try:
        m_dataStream_list = []
        for i in range(len(m_device_list)):
            if not m_device_list[i].DataStreams().empty():
                m_dataStream_list.append(m_device_list[i].DataStreams()[0].OpenDataStream())
        return m_dataStream_list 

    except Exception as e:
        print(e)
        logger.error(traceback.format_exc())
        return False


def set_roi(width, height, m_node_map_remote_device_list):
    try:
        offset_x = int((4512 - width)/2)
        offset_y = int((4512 - height)/2)
        # Get the minimum ROI and set it. After that there are no size restrictions anymore
        
        x_min = m_node_map_remote_device_list[1].FindNode("OffsetX").Minimum()
        y_min = m_node_map_remote_device_list[1].FindNode("OffsetY").Minimum()
        w_min = m_node_map_remote_device_list[1].FindNode("Width").Minimum()
        h_min = m_node_map_remote_device_list[1].FindNode("Height").Minimum()
        m_node_map_remote_device_list[1].FindNode("OffsetX").SetValue(x_min)
        m_node_map_remote_device_list[1].FindNode("OffsetY").SetValue(y_min)
        m_node_map_remote_device_list[1].FindNode("Width").SetValue(w_min)
        m_node_map_remote_device_list[1].FindNode("Height").SetValue(h_min)
        # Get the maximum ROI values
        x_max = m_node_map_remote_device_list[1].FindNode("OffsetX").Maximum()
        y_max = m_node_map_remote_device_list[1].FindNode("OffsetY").Maximum()
        w_max = m_node_map_remote_device_list[1].FindNode("Width").Maximum()
        h_max = m_node_map_remote_device_list[1].FindNode("Height").Maximum()

        if (offset_x < x_min) or (offset_y < y_min) or (offset_x > x_max) or (offset_y > y_max):
            return False
        elif (width < w_min) or (height < h_min) or ((offset_x + width) > w_max) or ((offset_y + height) > h_max):
            return False
        else:
            # Now, set final AOI
            m_node_map_remote_device_list[1].FindNode("OffsetX").SetValue(offset_x)
            m_node_map_remote_device_list[1].FindNode("OffsetY").SetValue(offset_y)
            m_node_map_remote_device_list[1].FindNode("Width").SetValue(width)
            m_node_map_remote_device_list[1].FindNode("Height").SetValue(height)
        return True
    except Exception as e:
        logger.error(traceback.format_exc())
        return False


def alloc_and_announce_buffers(m_dataStream_list, m_node_map_remote_device_list):
    try:
        for i in range(len(m_dataStream_list)):
            if m_dataStream_list[i]:
                # Flush queue and prepare all buffers for revoking
                m_dataStream_list[i].Flush(peak.DataStreamFlushMode_DiscardAll)
                # Clear all old buffers
                for buffer in m_dataStream_list[i].AnnouncedBuffers():
                    m_dataStream_list[i].RevokeBuffer(buffer)
                payload_size = m_node_map_remote_device_list[i].FindNode("PayloadSize").Value()

                # Get number of minimum required buffers
                num_buffers_min_required = m_dataStream_list[i].NumBuffersAnnouncedMinRequired()
             
                # Alloc buffers
                for count in range(num_buffers_min_required):
                    buffer = m_dataStream_list[i].AllocAndAnnounceBuffer(payload_size)
                    m_dataStream_list[i].QueueBuffer(buffer)
          
        return True
    except Exception as e:
        logger.error(traceback.format_exc())
        return False


def start_acquisition(m_dataStream_list, m_node_map_remote_device_list):
    try:
        for i in range(len(m_dataStream_list)):
            m_dataStream_list[i].StartAcquisition(peak.AcquisitionStartMode_Default, peak.DataStream.INFINITE_NUMBER)
            m_node_map_remote_device_list[i].FindNode("TLParamsLocked").SetValue(1)
            m_node_map_remote_device_list[i].FindNode("AcquisitionStart").Execute()

        return True
    except Exception as e:
        logger.error(traceback.format_exc())

        return False

def crop_center(image, cam_num):
    crop_width = 1208
    crop_height = 1024
    h, w = image.shape[:2]
    # print(cam_num,w, h)
    if cam_num == 'cam2':
        crop_width = 1208
        crop_height = 1024
        start_x = w*12 // 32 ## 16
        start_y = h*8 // 32 ## 16
        #image_output = image[start_y:start_y + crop_height, start_x:start_x + crop_width]
    # cam1
    else:
        crop_width = 1208
        crop_height = 1024
        start_x = w*11 // 32 ## 8
        start_y = h*7 // 32 ## 9
        #start_x = w*4 // 16
        #start_y = 1
        # part1 = image_rgb[:, 50:500]
        # part2 = image_rgb[:, 660:900]
        #part1 = image[138:-132, 974:1424]
        #part2 = image[138:-132, 1576:1824]
        #image_output = np.hstack((part1, part2))

    return image[start_y:start_y + crop_height, start_x:start_x + crop_width]
    #return image_output


# check alarm
def check_distance():
    check_error = 0
    while True:
        try:
            ser = serial.Serial(LASER_DEVICE_PATH, baudrate=19200, timeout=1)
            req = b'\x01\x04\x00\x00\x00\x01\x31\xca'
            ser.write(req)

            result = ser.read(6)
            data_length = result[2]
            hex_distance = result[3:3+data_length]
            distance = int((int.from_bytes(hex_distance, byteorder='big'))/10)
            logger.info(f"laser_value : {distance}mm")

            ser.close()

            return distance

        except KeyboardInterrupt:
            ser.close()
            exit()

        except Exception as e:
            check_error += 1
            ser.close()
            # raise
            logger.error(f"Error #{check_error} : {e}, ser.read: {result}")
            if check_error > 10:
               logger.error("Reboot after 1 min")
               time.sleep(60)
               os.system("/usr/sbin/reboot")
            continue

# file upload to s3 or minio
def upload_to_s3(file_type, image_list=None):
    today = datetime.date.today()

    if file_type == 'image':
        for path in image_list:
            image_name = path.split('/')[-1]

            date = image_name.split('-')[0]
            folder = f'{date[:4]}-{date[4:6]}-{date[6:]}'
            #print(f'{folder}/{image_name}')
            logger.info(f'{folder}/images/{image_name}')
            sdt_minio.upload_file(path, MINIO_BUCKET, f'{folder}/images/{image_name}')
            os.remove(path)

    elif file_type == 'laser_csv':
        yesterday = today - timedelta(days=1)
        file_name = f'{yesterday.year:04d}{yesterday.month:02d}{yesterday.day:02d}'

        laser_csv = sorted(glob.glob(f'{LASER_SAVE_PATH}/{file_name}*.csv'))
        total_laser_info = pd.DataFrame()
        for path in laser_csv:
            try:
                csv = pd.read_csv(path)
                total_laser_info = pd.concat([total_laser_info, csv], ignore_index=True)
                os.remove(path)

            except pd.errors.EmptyDataError as e:
                logger.error(f"Error: {path} pandas empty data error, {e}")

        laser_save_path = f'{LASER_SAVE_PATH}/{yesterday}-mv_laser_height.csv'
        laser_upload_path = f'{yesterday.year:04d}-{yesterday.month:02d}-{yesterday.day:02d}/mv_laser_height.csv'
        total_laser_info.to_csv(laser_save_path, index=False)
        #s3.Bucket(GSEPS_STAGE_BUCKET).upload_file(laser_save_path, f'{S3_UPLOAD_KEY}/year={yesterday.year}/month={yesterday.month:02d}/day={yesterday.day:02d}/mv_laser_height.csv')
        sdt_minio.upload_file(
                laser_save_path,
                MINIO_BUCKET,
                laser_upload_path
        )
        publisher.pub_laser(laser_upload_path)
        print("Successfully publish laser file to AMQP")
        #os.remove(laser_save_path)
        laser_flag = 1
        return laser_flag


def check_hour_for_laser(current_time):
    if current_time.minute == 0 and current_time.second == 0:
        return True

    return False


def main():

    #==================================
    #          CAM Setting            |
    #==================================

    logger.info(f'Cam Initialize.')

    # initialize library
    peak.Library.Initialize()
    
    # add logger error
    m_device_list, m_node_map_remote_device_list = open_camera()
    if not m_device_list:
        # error
        print(1)
        logger.error("CAM Load Fail")
        sys.exit(-1)
    logger.info(f'CAM Load.')
    set_camera_parameters(m_node_map_remote_device_list)
    logger.info(f'Set cameras parameters.')

    m_dataStream_list = prepare_acquisition(m_device_list)
    if not m_dataStream_list:
        # error
        print(2)
        logger.error("CAM prepare_acquisition Fail")
        sys.exit(-2)
    
    #if not set_roi_temp(1208, 1024, m_node_map_remote_device_list):
    #    # error
    #    print(3)
    #    logger.error("CAM Load set_roi Fail")
    #    sys.exit(-3)
    if not alloc_and_announce_buffers(m_dataStream_list, m_node_map_remote_device_list):
        # error
        print(4)
        logger.error("CAM alloc_and_announce_buffers Fail")
        sys.exit(-4)


    if not start_acquisition(m_dataStream_list, m_node_map_remote_device_list):
        # error
        print(5)
        logger.error("CAM Start_Acquisition Fail")
        sys.exit(-5)


    #==================================
    #          Component Setting      |
    #==================================

    #image_info = {}
    image_info = dict()
    laser_history = pd.DataFrame()


    #==================================
    #   Image Acqusition Loop Start   |
    #==================================
    while True:
        try:
            image_save_path = info['image_save_path']
            if not os.path.exists(image_save_path):
                os.makedirs(image_save_path)
            
            # Check Current Time
            now_datetime = datetime.datetime.now()
            now_unix = int(now_datetime.timestamp())
            now = now_datetime.strftime("%Y%m%d-%H%M%S%f")[:-3]
            
            # Get Laser Value
            laser_value = check_distance()
            event_flag = 0

            ######### test ########
            # 295 <= value  <=300
            if 255 <= laser_value <= 265:
                event_flag = 1
                logger.info(f"Capture Start at {laser_value}")
                
                # ===================
                # |     CAM 2       |
                # ===================
                buffer_2 = m_dataStream_list[1].WaitForFinishedBuffer(500)
                image = ids_peak_ipl.Image.CreateFromSizeAndBuffer(
                    buffer_2.PixelFormat(),
                    buffer_2.BasePtr(),
                    buffer_2.Size(),
                    buffer_2.Width(),
                    buffer_2.Height()
                )
                image_processed_2 = image.ConvertTo(ids_peak_ipl.PixelFormatName_BGRa8, ids_peak_ipl.ConversionMode_Fast)
                # Queue buffer again
                m_dataStream_list[1].QueueBuffer(buffer_2)
                    

                # ===================
                # |     CAM 1       |
                # ===================
                buffer_1 = m_dataStream_list[0].WaitForFinishedBuffer(500)
                image = ids_peak_ipl.Image.CreateFromSizeAndBuffer(
                    buffer_1.PixelFormat(),
                    buffer_1.BasePtr(),
                    buffer_1.Size(),
                    buffer_1.Width(),
                    buffer_1.Height()
                )
                image_processed = image.ConvertTo(ids_peak_ipl.PixelFormatName_BGRa8, ids_peak_ipl.ConversionMode_Fast)
                # Queue buffer again
                m_dataStream_list[0].QueueBuffer(buffer_1)


                # image crop and save
                # cam1
                cam1_img_origin = image_processed.get_numpy()
                cam1_img = crop_center(cam1_img_origin,'cam1')
                cam1_image_name = f'{now}_cam1_{laser_value}.jpg'
                cam1_image_path = os.path.join(image_save_path, cam1_image_name)
                cv2.imwrite(cam1_image_path, cam1_img)
                logger.info(f"Save image file {cam1_image_path}")
                
                # cam2
                cam2_img_origin = image_processed_2.get_numpy()
                cam2_img = crop_center(cam2_img_origin,'cam2')
                cam2_image_name = f'{now}_cam2_{laser_value}.jpg'
                cam2_image_path = os.path.join(image_save_path, cam2_image_name)
                cv2.imwrite(cam2_image_path, cam2_img)
                logger.info(f"Save image file {cam2_image_path}")
                # Upload image to MinIO(inference server)
                image_list = [cam1_image_path, cam2_image_path]
                upload_images = [cam1_image_name,cam2_image_name]


                # Upload image to MinIO(inference server)
                try:
                    upload_to_s3('image', image_list)
                    logger.info(f'Successfully Uploaded To S3!. {upload_images}')
                except Exception as e:
                    logger.error(f"Upload Error is Occured {e}")

                # publish
                image_info = {'to': {"cam1_image_name": upload_images[0],
                                     "cam2_image_name": upload_images[1],
                                     "laser": laser_value,
                                     "bucket": "gseps-daily"}}

                if publisher.check_server_state():
                    publisher.pub(image_info)
                    logger.info("Successfully publish to AMQP")
                else:
                    logger.info("server_state: False")
                    

            else:
                pass
                #logger.info(f"None Capture {laser_value}")


            if 50 <= laser_value < 500:
                current_laser_info = pd.DataFrame([{"timestamp": now_unix,
                                                    "laser_value": laser_value,
                                                    "event": event_flag}])

                laser_history = pd.concat([laser_history, current_laser_info], ignore_index=True)
            
            current_time = datetime.datetime.now()
            
            if current_time.minute == 0:
                today = datetime.date.today()
                laser_save_hour = (current_time - timedelta(hours=1)).strftime('%Y%m%d-%H')
                hour = current_time.hour
                second = current_time.second

                date = laser_save_hour.split('-')[0]
                folder = f'{date[:4]}-{date[4:6]}-{date[6:]}'

                if not os.path.exists(f'{LASER_SAVE_PATH}/{laser_save_hour}.csv'):
                    laser_history.to_csv(f'{LASER_SAVE_PATH}/{laser_save_hour}.csv', index=False)
                    try:
                        sdt_minio.upload_file(f'{LASER_SAVE_PATH}/{laser_save_hour}.csv', MINIO_BUCKET, f'{folder}/laser/{laser_save_hour}.csv')
                    except:
                        logger.error(f"Upload Error is occured")

                    laser_history = pd.DataFrame()

                if hour == 0 and laser_flag == 0:
                    laser_flag = upload_to_s3('laser_csv')
            elif current_time.minute == 1:
                laser_flag = 0
        
            time.sleep(0.3)
    
        except Exception as e:
            logger.error(traceback.format_exc())
            exit()

    peak.Library.Close()
    sys.exit(0)


if __name__ == '__main__':
    publisher = Publisher()
    main()

