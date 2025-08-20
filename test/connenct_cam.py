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
m_device = None
m_dataStream = None
m_node_map_remote_device = None

m_device_2 = None
m_dataStream_2 = None
m_node_map_remote_device_2 = None

m_device_3 = None
m_dataStream_3 = None
m_node_map_remote_device_3 = None




def open_camera():
    global m_device, m_node_map_remote_device, m_device_2, m_device_3, m_node_map_remote_device_2,m_node_map_remote_device_3
  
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
        print(device_count)
        if device_manager.Devices()[0].IsOpenable() and device_manager.Devices()[1].IsOpenable() and device_manager.Devices()[2].IsOpenable():

            m_device = device_manager.Devices()[1].OpenDevice(peak.DeviceAccessType_Control)
            # Get NodeMap of the RemoteDevice for all accesses to the GenICam NodeMap tree
            m_node_map_remote_device = m_device.RemoteDevice().NodeMaps()[0]
            
            m_device_2 = device_manager.Devices()[0].OpenDevice(peak.DeviceAccessType_Control)
            m_node_map_remote_device_2 = m_device_2.RemoteDevice().NodeMaps()[0]

            m_device_3 = device_manager.Devices()[2].OpenDevice(peak.DeviceAccessType_Control)
            m_node_map_remote_device_3 = m_device_3.RemoteDevice().NodeMaps()[0]

            print('cam1 (w, h)', m_node_map_remote_device.FindNode("Width").Value(), m_node_map_remote_device.FindNode("Height").Value())
            print('cam2 (w, h)', m_node_map_remote_device_2.FindNode("Width").Value(), m_node_map_remote_device_2.FindNode("Height").Value())
            print('cam3 (w, h)', m_node_map_remote_device_3.FindNode("Width").Value(), m_node_map_remote_device_3.FindNode("Height").Value())
        return True

    except Exception as e:
        print(e)
        logger.error(traceback.format_exc())

        return False


def prepare_acquisition():
    global m_dataStream, m_dataStream_2, m_dataStream_3
    try:
        data_streams = m_device.DataStreams()
        data_streams_2 = m_device_2.DataStreams()
        data_streams_3 = m_device_3.DataStreams()
        if data_streams.empty() or data_streams_2.empty() or data_streams_3.empty():
            # no data streams available
            return False
        m_dataStream = m_device.DataStreams()[0].OpenDataStream()
        m_dataStream_2 = m_device_2.DataStreams()[0].OpenDataStream()
        m_dataStream_3 = m_device_3.DataStreams()[0].OpenDataStream()
        return True

    except Exception as e:
        print(e)
        logger.error(traceback.format_exc())

        return False


def set_roi(width, height):
    try:
        offset_x = int((4512 - width)/2)
        offset_y = int((4512 - height)/2)
        # Get the minimum ROI and set it. After that there are no size restrictions anymore
        x_min = m_node_map_remote_device.FindNode("OffsetX").Minimum()
        y_min = m_node_map_remote_device.FindNode("OffsetY").Minimum()
        w_min = m_node_map_remote_device.FindNode("Width").Minimum()
        h_min = m_node_map_remote_device.FindNode("Height").Minimum()

        m_node_map_remote_device.FindNode("OffsetX").SetValue(x_min)
        m_node_map_remote_device.FindNode("OffsetY").SetValue(y_min)
        m_node_map_remote_device.FindNode("Width").SetValue(w_min)
        m_node_map_remote_device.FindNode("Height").SetValue(h_min)

        # Get the maximum ROI values
        x_max = m_node_map_remote_device.FindNode("OffsetX").Maximum()
        y_max = m_node_map_remote_device.FindNode("OffsetY").Maximum()
        w_max = m_node_map_remote_device.FindNode("Width").Maximum()
        h_max = m_node_map_remote_device.FindNode("Height").Maximum()

        if (offset_x < x_min) or (offset_y < y_min) or (offset_x > x_max) or (offset_y > y_max):
            return False
        elif (width < w_min) or (height < h_min) or ((offset_x + width) > w_max) or ((offset_y + height) > h_max):
            return False
        else:
            # Now, set final AOI
            m_node_map_remote_device.FindNode("OffsetX").SetValue(offset_x)
            m_node_map_remote_device.FindNode("OffsetY").SetValue(offset_y)
            m_node_map_remote_device.FindNode("Width").SetValue(width)
            m_node_map_remote_device.FindNode("Height").SetValue(height)

            return True
    except Exception as e:
        logger.error(traceback.format_exc())

        return False


def alloc_and_announce_buffers():
    try:
        if m_dataStream and m_dataStream_2 and m_dataStream_3:
            # cam1
            # Flush queue and prepare all buffers for revoking
            m_dataStream.Flush(peak.DataStreamFlushMode_DiscardAll)

            # Clear all old buffers
            for buffer in m_dataStream.AnnouncedBuffers():
                m_dataStream.RevokeBuffer(buffer)

            payload_size = m_node_map_remote_device.FindNode("PayloadSize").Value()

            # Get number of minimum required buffers
            num_buffers_min_required = m_dataStream.NumBuffersAnnouncedMinRequired()
             
            # Alloc buffers
            for count in range(num_buffers_min_required):
                buffer = m_dataStream.AllocAndAnnounceBuffer(payload_size)
                m_dataStream.QueueBuffer(buffer)
            
            # cam2
            m_dataStream_2.Flush(peak.DataStreamFlushMode_DiscardAll)
            
            for buffer in m_dataStream_2.AnnouncedBuffers():
                m_dataStream_2.RevokeBuffer(buffer)
            
            payload_size_2 = m_node_map_remote_device_2.FindNode("PayloadSize").Value()
            num_buffers_min_required_2 = m_dataStream_2.NumBuffersAnnouncedMinRequired()
            
            for count in range(num_buffers_min_required_2):
                buffer = m_dataStream_2.AllocAndAnnounceBuffer(payload_size_2)
                m_dataStream_2.QueueBuffer(buffer)
            
            # cam3
            m_dataStream_3.Flush(peak.DataStreamFlushMode_DiscardAll)
            
            for buffer in m_dataStream_3.AnnouncedBuffers():
                m_dataStream_3.RevokeBuffer(buffer)
            
            payload_size_3 = m_node_map_remote_device_3.FindNode("PayloadSize").Value()
            num_buffers_min_required_3 = m_dataStream_3.NumBuffersAnnouncedMinRequired()
            
            for count in range(num_buffers_min_required_3):
                buffer = m_dataStream_3.AllocAndAnnounceBuffer(payload_size_3)
                m_dataStream_3.QueueBuffer(buffer)
            
            return True
    except Exception as e:
        logger.error(traceback.format_exc())

        return False


def start_acquisition():
    try:
        m_dataStream.StartAcquisition(peak.AcquisitionStartMode_Default, peak.DataStream.INFINITE_NUMBER)
        m_node_map_remote_device.FindNode("TLParamsLocked").SetValue(1)
        m_node_map_remote_device.FindNode("AcquisitionStart").Execute()
        # m_node_map_remote_device.FindNode("DeviceRegistersStreamingStart").Execute()
        
        m_dataStream_2.StartAcquisition(peak.AcquisitionStartMode_Default, peak.DataStream.INFINITE_NUMBER)
        m_node_map_remote_device_2.FindNode("TLParamsLocked").SetValue(1)
        m_node_map_remote_device_2.FindNode("AcquisitionStart").Execute()
        # m_node_map_remote_device.FindNode("DeviceRegistersStreamingStart").Execute()
        
        m_dataStream_3.StartAcquisition(peak.AcquisitionStartMode_Default, peak.DataStream.INFINITE_NUMBER)
        m_node_map_remote_device_3.FindNode("TLParamsLocked").SetValue(1)
        m_node_map_remote_device_3.FindNode("AcquisitionStart").Execute()
        # m_node_map_remote_device.FindNode("DeviceRegistersStreamingStart").Execute()

        return True
    except Exception as e:
        logger.error(traceback.format_exc())

        return False



def main():

    #==================================
    #          CAM Setting            |
    #==================================

    logger.info(f'Cam Initialize.')

    # initialize library
    peak.Library.Initialize()
    
    # add logger error
    if not open_camera():
        # error
        print(1)
        logger.error("CAM Load Fail")
        sys.exit(-1)
    

    logger.info(f'CAM Load.')

    if not prepare_acquisition():
        # error
        print(2)
        logger.error("CAM prepare_acquisition Fail")
        sys.exit(-2)

    
    if not set_roi(1208, 1024):
        # error
        print(3)
        logger.error("CAM Load set_roi Fail")
        sys.exit(-3)

    if not alloc_and_announce_buffers():
        # error
        print(4)
        logger.error("CAM alloc_and_announce_buffers Fail")
        sys.exit(-4)


    if not start_acquisition():
        # error
        print(5)
        logger.error("CAM Start_Acquisition Fail")
        sys.exit(-5)




    #==================================
    #   Image Acqusition Loop Start   |
    #==================================


    while True:
        try:
            # Check Current Time
            now_datetime = datetime.datetime.now()
            now_unix = int(now_datetime.timestamp())
            now = now_datetime.strftime("%Y%m%d-%H%M%S%f")[:-3]
 
            # ===================
            # |     CAM 1       |
            # ===================
            buffer_1 = m_dataStream.WaitForFinishedBuffer(1000)
            image = ids_peak_ipl.Image.CreateFromSizeAndBuffer(
                buffer_1.PixelFormat(),
                buffer_1.BasePtr(),
                buffer_1.Size(),
                buffer_1.Width(),
                buffer_1.Height()
            )
            image_processed = image.ConvertTo(ids_peak_ipl.PixelFormatName_BGRa8, ids_peak_ipl.ConversionMode_Fast)
            # Queue buffer again
            m_dataStream.QueueBuffer(buffer_1)
            #img_numpy = image_processed.get_numpy()
            cam1_img = image_processed.get_numpy()
 
            # ===================
            # |     CAM 2       |
            # ===================
            buffer_2 = m_dataStream_2.WaitForFinishedBuffer(1000)
            image = ids_peak_ipl.Image.CreateFromSizeAndBuffer(
                buffer_2.PixelFormat(),
                buffer_2.BasePtr(),
                buffer_2.Size(),
                buffer_2.Width(),
                buffer_2.Height()
            )
            image_processed_2 = image.ConvertTo(ids_peak_ipl.PixelFormatName_BGRa8, ids_peak_ipl.ConversionMode_Fast)
            # Queue buffer again
            m_dataStream_2.QueueBuffer(buffer_2)
            cam2_img = image_processed_2.get_numpy()
 
            # ===================
            # |     CAM 3       |
            # ===================
            buffer_3 = m_dataStream_3.WaitForFinishedBuffer(1000)
            image = ids_peak_ipl.Image.CreateFromSizeAndBuffer(
                buffer_3.PixelFormat(),
                buffer_3.BasePtr(),
                buffer_3.Size(),
                buffer_3.Width(),
                buffer_3.Height()
            )
            image_processed_3 = image.ConvertTo(ids_peak_ipl.PixelFormatName_BGRa8, ids_peak_ipl.ConversionMode_Fast)
            # Queue buffer again
            m_dataStream_3.QueueBuffer(buffer_3)
            cam3_img = image_processed_3.get_numpy()
            

            # save image
            cam1_image_name = f'{now}_cam1.jpg'
            cam2_image_name = f'{now}_cam2.jpg'
            cam3_image_name = f'{now}_cam3.jpg'
            image_save_path = info['image_save_path']
 
            if not os.path.exists(image_save_path):
                os.makedirs(image_save_path)
 
            cam1_image_path = os.path.join(image_save_path, cam1_image_name)
            cam2_image_path = os.path.join(image_save_path, cam2_image_name)
            cam3_image_path = os.path.join(image_save_path, cam3_image_name)
            cv2.imwrite(cam1_image_path, cam1_img)
            cv2.imwrite(cam2_image_path, cam2_img)
            cv2.imwrite(cam3_image_path, cam3_img)
            logger.info(f"Save image file {cam1_image_path}, {cam2_image_path}, {cam3_image_path}")

                      

        except Exception as e:
            logger.error(traceback.format_exc())
            exit()

    peak.Library.Close()
    sys.exit(0)


if __name__ == '__main__':
    main()

