#!/usr/bin/python3
import os
import sys
import json
import time
import datetime
from datetime import timedelta
import traceback
import logging.handlers

import cv2
import glob
import pandas as pd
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
    filename=f"./test_cam.log",
    maxBytes=1024000,
    backupCount=3,
    mode='a')

log_fileHandler.setFormatter(formatter)
logger.addHandler(log_fileHandler)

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


###############################################
#              Camera Variable                #
###############################################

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
        print('device count: ',device_count)
        m_device_list = []
        m_node_map_remote_device_list = []
        for i in range(device_count):
            if device_manager.Devices()[i].IsOpenable():
                print(f'cam{i} is openable:')
                m_device = device_manager.Devices()[i].OpenDevice(peak.DeviceAccessType_Control)
                m_node_map_remote_device = m_device.RemoteDevice().NodeMaps()[0]
                m_device_list.append(m_device)
                m_node_map_remote_device_list.append(m_node_map_remote_device)
            else:
                print(f'cam{i} is not openable:')

        return m_device_list, m_node_map_remote_device_list

    except Exception as e:
        print(e)
        logger.error(traceback.format_exc())

        return False


def prepare_acquisition(m_device_list):
    try:
        print('m_device_list:', len(m_device_list))
        m_dataStream_list = []
        for i in range(len(m_device_list)):
            if not m_device_list[i].DataStreams().empty():
                m_dataStream_list.append(m_device_list[i].DataStreams()[0].OpenDataStream())
        print('m_dataStream_list len: ',len(m_dataStream_list))
        return m_dataStream_list 

    except Exception as e:
        print(e)
        logger.error(traceback.format_exc())
        return False

def set_roi_temp(w, h, m_node_map_remote_device_list):
    try:

        x_min = m_node_map_remote_device_list[1].FindNode("OffsetX").Minimum()
        y_min = m_node_map_remote_device_list[1].FindNode("OffsetY").Minimum()
        w_min = m_node_map_remote_device_list[1].FindNode("Width").Minimum()
        h_min = m_node_map_remote_device_list[1].FindNode("Height").Minimum()
        print(x_min, y_min, w_min, h_min)

        #m_node_map_remote_device_list[1].FindNode("OffsetX").SetValue(x_min)
        #m_node_map_remote_device_list[1].FindNode("OffsetY").SetValue(y_min)
        #m_node_map_remote_device_list[1].FindNode("Width").SetValue(256)
        #m_node_map_remote_device_list[1].FindNode("Height").SetValue(256)
        
        #x_min2 = m_node_map_remote_device_list[2].FindNode("OffsetX").Minimum()
        #y_min2 = m_node_map_remote_device_list[2].FindNode("OffsetY").Minimum()
        #print(x_min2, y_min2)
        #m_node_map_remote_device_list[2].FindNode("OffsetX").SetValue(x_min2)
        #m_node_map_remote_device_list[2].FindNode("OffsetY").SetValue(y_min2)
        #m_node_map_remote_device_list[2].FindNode("Width").SetValue(256)
        #m_node_map_remote_device_list[2].FindNode("Height").SetValue(256)
    except Exception as e:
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
    print(cam_num,w, h)
    start_x = w // 2 - crop_width // 2
    start_y = h // 2 - crop_height // 2
    return image[start_y:start_y + crop_height, start_x:start_x + crop_width]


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
 
            # ===================
            # |     CAM 1       |
            # ===================
            buffer_1 = m_dataStream_list[0].WaitForFinishedBuffer(1000)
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
            #img_numpy = image_processed.get_numpy()
            cam1_img_origin = image_processed.get_numpy()
            
            # image crop
            cam1_img = crop_center(cam1_img_origin,'cam1')
            # save image
            cam1_image_name = f'{now}_cam1.jpg'
            cam1_image_path = os.path.join(image_save_path, cam1_image_name)
            cv2.imwrite(cam1_image_path, cam1_img)
            logger.info(f"Save image file {cam1_image_path}")
 
            # ===================
            # |     CAM 2       |
            # ===================
            buffer_2 = m_dataStream_list[1].WaitForFinishedBuffer(1000)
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
            cam2_img_origin = image_processed_2.get_numpy()
            # image crop
            cam2_img = crop_center(cam2_img_origin, 'cam2')
            # save image
            cam2_image_name = f'{now}_cam2.jpg'
            cam2_image_path = os.path.join(image_save_path, cam2_image_name)
            cv2.imwrite(cam2_image_path, cam2_img)
            logger.info(f"Save image file {cam2_image_path}")
            

            # ===================
            # |     CAM 3       |
            # ===================
            buffer_3 = m_dataStream_list[2].WaitForFinishedBuffer(1000)
            image = ids_peak_ipl.Image.CreateFromSizeAndBuffer(
                buffer_3.PixelFormat(),
                buffer_3.BasePtr(),
                buffer_3.Size(),
                buffer_3.Width(),
                buffer_3.Height()
            )
            image_processed_3 = image.ConvertTo(ids_peak_ipl.PixelFormatName_BGRa8, ids_peak_ipl.ConversionMode_Fast)
            # Queue buffer again
            m_dataStream_list[2].QueueBuffer(buffer_3)
            cam3_img_origin = image_processed_3.get_numpy()
            # image crop
            cam3_img = crop_center(cam3_img_origin, 'cam3')
            # save image
            cam3_image_name = f'{now}_cam3.jpg'
            cam3_image_path = os.path.join(image_save_path, cam3_image_name)
            cv2.imwrite(cam3_image_path, cam3_img)
            logger.info(f"Save image file {cam3_image_path}")
            

 

        except Exception as e:
            logger.error(traceback.format_exc())
            exit()

    peak.Library.Close()
    sys.exit(0)


if __name__ == '__main__':
    main()

