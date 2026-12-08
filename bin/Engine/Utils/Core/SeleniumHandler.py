import json, os
from selenium import webdriver
from bin.Engine.Utils.SetUp import Setup

class seleniumHandler:                          
    def __init__(self):
        self.SeleniumDriver = None
        self.SeleniumPath = None
        self.SettingsPath = os.path.join(os.getcwd(), "bin", "Log", "Setting")

    def LoadSettings(self):
        try:
            if not os.path.exists(self.SettingsPath):
                Setup(hidden=True).RestartScript()
            with open(self.SeleniumPath, "r") as file:
                contents = json.loads(file.read())
            

        except Exception as error:
            print(error)