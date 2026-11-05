#!/usr/bin/env python

#
# This script updates version 1 with the ability to generate 
# IFTTT notifications.
#
#
#

# Requires the pyRF24 library (replaces the manually built RF24 and RF24Network bindings):
#   pip install pyrf24
# SPI must be enabled (sudo raspi-config > Interface Options > SPI).
# The IFTTT key is read from the IFTTT_KEY environment variable.

from __future__ import print_function
import os
import time
from struct import *
from pyrf24 import RF24, RF24Network, RF24NetworkHeader

import sqlite3
import sys
from time import gmtime, strftime
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import requests
import RPi.GPIO as GPIO     	## Import GPIO Library


def log_values(sensor_id, temp, hum):
        GPIO.output(pin, GPIO.HIGH)  ## Turn on GPIO pin (HIGH)

        conn=sqlite3.connect('/var/www/lab_app/lab_app.db')  # It is important to provide an
							                                               # absolute path to the database
                                                             # file, otherwise Cron won't be
                                                             # able to find it!
        curs=conn.cursor()
        print("Update database...")
        curs.execute("INSERT INTO temperatures values(datetime(CURRENT_TIMESTAMP, 'localtime'), ?, ?)", (sensor_id,float(temp)))

        curs.execute("INSERT INTO humidities values(datetime(CURRENT_TIMESTAMP, 'localtime'), ?, ?)", (sensor_id,float(hum)))
        conn.commit()
        conn.close()

        # Create a new record in the Google Sheet
        print("Update Google Sheet...")
        scope = ['https://spreadsheets.google.com/feeds','https://www.googleapis.com/auth/drive']
        creds = ServiceAccountCredentials.from_json_keyfile_name('/var/www/lab_app/raspberry-pi-full-stack-1-f37054328cf5.json', scope)
        client = gspread.authorize(creds)
        sheet = client.open('Temperature and Humidity').sheet1
        row = [strftime("%Y-%m-%d %H:%M:%S", gmtime()),sensor_id,temp,hum]  # Not using round because temp and hum are already strings
        sheet.append_row(row)

        print("Email alert if needed...")
        if temp > 40 or hum > 60: # convert string to floats so we can do this test
            email_alert(sensor_id, temp, hum)

        GPIO.output(pin, GPIO.LOW)   ## Turn off GPIO pin (LOW)

def email_alert(device_id, temp, hum):
    report = {}
    report["value1"] = device_id
    report["value2"] = temp
    report["value3"] = hum
    requests.post("https://maker.ifttt.com/trigger/RPiFS_report/with/key/" + os.environ["IFTTT_KEY"], data=report)

GPIO.setwarnings(False)
pin = 7                     	## We're working with pin 7
GPIO.setmode(GPIO.BOARD)    	## Use BOARD pin numbering
GPIO.setup(pin, GPIO.OUT)   	## Set pin 7 to OUTPUT

# pyRF24 uses the Linux SPIDEV driver, so the constructor takes the CE GPIO number
# and the SPI chip select number (not a speed constant).
# CE on GPIO22 (physical pin 15), CSN on CE0 (GPIO8, /dev/spidev0.0)
radio = RF24(22, 0)
network = RF24Network(radio)

millis = lambda: int(round(time.time() * 1000))
octlit = lambda n: int(n, 8)

# Address of our node in Octal format (01, 021, etc)
this_node = octlit("00")

# Address of the other node
other_node = octlit("01")

if not radio.begin():
    raise RuntimeError("The nRF24L01 radio is not responding. Check the wiring and that SPI is enabled.")
time.sleep(0.1)
radio.channel = 90
network.begin(this_node)
radio.printDetails()
packets_sent = 0
last_sent = 0

while 1:
    network.update()
    while network.available():
        header, payload = network.read(12) #8
        print("payload length ", len(payload))
        #ms, number = unpack('<LL', bytes(payload))
        #print('Received payload ', number, ' at ', ms, ' from ', oct(header.from_node))
        print(payload.decode())
        values = payload.decode().split(",")

        #print("--------")
        #print("Temperature: ", values[1], "°C")
        #print("Humidity: ", values[0], " %")
        #print("Sensor ID: ", header.from_node)
        #print("Header Type: ", str((chr(header.type))))


        # Save these values in the database
        # To make sure we have proper numbers, we'll convert the strings to numbers.
        # If the conversion succeeds, we'll record in the database and the Google Sheet.
        #temperature = values[1]
        #humidity = values[0]
        try:
            print("--------")
            print("Temperature: ", values[1])
            print("Humidity: ", values[0])
            print("Sensor ID: ", header.from_node)
            print("Header Type: ", str((chr(header.type))))
            print("--------")
            temperature = float(values[1][0:5])
            humidity = float(values[0][0:5])
            log_values(header.from_node, temperature, humidity)
        except Exception as error:
            print('Error: ', error)
            print("Unable to process the data received from node ", header.from_node, ". Data: ", values )
        #log_values(header.from_node, values[1], values[0])
        print("---------")
    time.sleep(1)
