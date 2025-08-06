import os
import time
import json
import datetime
import speech_recognition as sr
import pyttsx3
import wmi
import pywhatkit
import pyautogui
import webbrowser
import schedule
import threading
import re
import random

import urllib.parse
import queue
from urllib.parse import quote
import sys
import psutil
import wikipedia
import subprocess
import requests  # Added missing import
import pyjokes   # Added missing import
import flet as ft
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor
from transformers import pipeline

# Configuration
CONTACTS_FILE = "contacts.json"
PENDING_EDITS_FILE = "pending_edits.json"

# Global variables and initialization
listener = sr.Recognizer()
executor = ThreadPoolExecutor(max_workers=8)
VOICE_INDEX = 1  # Use Zira (or 0 for David)

# Create a queue for thread-safe TTS operations
tts_queue = queue.Queue()
tts_lock = threading.Lock()

# Voice Assistant Backend with improved voice initialization
def initialize_engine():
    try:
        engine = pyttsx3.init()
        voices = engine.getProperty("voices")
        print(f"Found {len(voices)} available voices")
        for i, voice in enumerate(voices):
            print(f"Voice {i}: {voice.name} ({voice.id})")
        voice_index = min(VOICE_INDEX, len(voices) - 1)  # Make sure we use a valid index
        print(f"Using voice index: {voice_index}")
        engine.setProperty("voice", voices[voice_index].id)
        engine.setProperty("rate", 170)
        engine.setProperty("volume", 1.0)
        return engine
    except Exception as e:
        print(f"Error initializing speech engine: {str(e)}")
        try:
            print("Attempting fallback initialization...")
            if os.name == 'nt':
                engine = pyttsx3.init('sapi5')
            elif os.name == 'posix':
                engine = pyttsx3.init('nsss' if 'darwin' in sys.platform else 'espeak')
            else:
                engine = pyttsx3.init()
            engine.setProperty("rate", 170)
            engine.setProperty("volume", 1.0)
            try:
                voices = engine.getProperty("voices")
                if voices:
                    engine.setProperty("voice", voices[0].id)
            except:
                pass
            return engine
        except Exception as e2:
            print(f"Fallback initialization also failed: {str(e2)}")
            print("Voice functionality may be limited.")
            class DummyEngine:
                def say(self, text):
                    print(f"[VOICE DISABLED] Would say: {text}")
                def runAndWait(self):
                    pass
                def getProperty(self, prop):
                    return []
                def setProperty(self, prop, value):
                    pass
            return DummyEngine()

# Initialize the speech engine
engine = initialize_engine()

# Theme color sets
class ThemeColors:
    def __init__(self, is_dark=True):
        if is_dark:
            # Dark theme colors
            self.background_gradient = ["#16161A", "#242629"]
            self.card_bg = "#242629"
            self.primary = "#7F5AF0"
            self.secondary = "#4DD0E1"
            self.danger = "#FF5470"
            self.text_primary = "#FFFFFE"
            self.text_secondary = "#94A1B2"
            self.border = "#2D2E33"
            self.button_secondary = "#2D2E33"
        else:
            # Light theme colors
            self.background_gradient = ["#F2F5F7", "#E4EBF1"]
            self.card_bg = "#FFFFFF"
            self.primary = "#6246EA"
            self.secondary = "#00B5D8"
            self.danger = "#E53E3E"
            self.text_primary = "#2D3748"
            self.text_secondary = "#718096"
            self.border = "#E2E8F0"
            self.button_secondary = "#EDF2F7"

# Fixed speak function to avoid engine conflicts
def speak(text):
    if not text:
        text = 'Good morning team, how can I assist you today?'
    print(f"Speaking: {text}")
    
    # Add the text to the queue for thread-safe processing
    tts_queue.put(text)
    
    # Process the queue immediately in the current thread
    # This ensures immediate response in the main thread
    process_tts_queue()

def speak_threadsafe(text):
    """Put speech in queue to be spoken by the main thread"""
    if not text:
        return
    tts_queue.put(text)

def process_tts_queue():
    """Process any pending TTS requests in the queue"""
    try:
        while not tts_queue.empty():
            text = tts_queue.get()
            print(f"Assistant: {text}")
            with tts_lock:
                # Use direct engine reference to avoid thread issues
                engine.say(text)
                engine.runAndWait()
    except Exception as e:
        print(f"Error processing TTS queue: {str(e)}")

def log_message(message, log_text=None, page=None):
    if log_text:
        log_text.value = message
        if page:
            page.update()
    print(message)

def get_command():
    # Initialize recognizer on every call to avoid context issues
    recognizer = sr.Recognizer()
    recognizer.energy_threshold = 250  # Adjust for better sensitivity
    recognizer.pause_threshold = 0.8   # Adjust for better recognition

    try:
        with sr.Microphone() as source:
            print("Listening...")
            # Use dynamic energy threshold adjustment
            recognizer.adjust_for_ambient_noise(source, duration=0.5)
            audio = recognizer.listen(source, timeout=5)
            print("Processing audio...")
            query = recognizer.recognize_google(audio).lower()
            print(f"User said: {query}")
            return query
    except sr.WaitTimeoutError:
        print("Listening timed out")
        return "none"
    except sr.UnknownValueError:
        print("Could not understand audio")
        return "none"
    except sr.RequestError as e:
        print(f"Could not request results from Google Speech Recognition service; {e}")
        return "none"
    except Exception as e:
        print(f"Voice recognition error: {e}")
        return "none"

def get_command_with_retry(max_retries=2):
    for attempt in range(max_retries + 1):
        query = get_command()
        if query != "none":
            return query
        if attempt < max_retries:
            print(f"Retry {attempt+1}/{max_retries}")
            time.sleep(0.5)
    return "none"

def load_contacts():
    """Load contacts from file"""
    if os.path.exists(CONTACTS_FILE):
        with open(CONTACTS_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_contacts(contacts):
    """Save contacts to file"""
    with open(CONTACTS_FILE, 'w') as f:
        json.dump(contacts, f, indent=4)

def load_pending_edits():
    """Load pending edits from file"""
    if os.path.exists(PENDING_EDITS_FILE):
        with open(PENDING_EDITS_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_pending_edits(pending_edits):
    """Save pending edits to file"""
    with open(PENDING_EDITS_FILE, 'w') as f:
        json.dump(pending_edits, f, indent=4)

def add_contact():
    """Add a new contact"""
    speak("Please tell me the contact name")
    name = get_command_with_retry()
    if not name or name == "none":
        speak("I couldn't understand the name. Please try again later.")
        return

    speak("Please tell me the phone number with country code")
    phone = get_command_with_retry()
    if not phone or phone == "none":
        speak("I couldn't understand the phone number. Please try again later.")
        return

    # Clean up phone number - keep only digits
    phone = re.sub(r'\D', '', phone)

    # Ensure it has a country code
    if not phone.startswith('+'):
        phone = '+' + phone

    contacts = load_contacts()
    contacts[name] = phone
    save_contacts(contacts)
    speak(f"Contact {name} with phone number {phone} has been added successfully")

def list_contacts():
    """List all saved contacts"""
    contacts = load_contacts()
    if not contacts:
        speak("You don't have any saved contacts.")
        return

    speak("Here are your saved contacts:")
    for name, phone in contacts.items():
        speak(f"{name}: {phone}")

def open_whatsapp_chat(phone_number):
    """Open WhatsApp chat with a specific phone number"""
    # Format for WhatsApp web API - ensure proper formatting
    # Remove any '+' sign from the beginning and ensure it has a country code
    if phone_number.startswith('+'):
        phone_number = phone_number[1:]

    # Use the formatted API URL
    url = f"https://web.whatsapp.com/send?phone={phone_number}"
    webbrowser.open(url)

    # Don't use speak in this function as it may be called from a background thread
    print("Opening WhatsApp Web...")
    time.sleep(10)  # Adjust based on internet speed

def send_message_to_contact():
    """Send a message to a contact"""
    contacts = load_contacts()
    if not contacts:
        speak("You don't have any saved contacts. Please add a contact first.")
        return

    speak("Who would you like to send a message to?")
    contact_name = get_command_with_retry()
    if not contact_name or contact_name == "none":
        speak("I couldn't understand the contact name. Please try again later.")
        return

    phone_number = None
    for name, phone in contacts.items():
        if contact_name.lower() in name.lower():
            phone_number = phone
            contact_name = name  # Use the exact name from contacts
            break

    if not phone_number:
        speak(f"I couldn't find a contact named {contact_name}")
        return

    speak(f"What message would you like to send to {contact_name}?")
    message = get_command_with_retry()
    if not message or message == "none":
        speak("I couldn't understand your message. Please try again later.")
        return

    # Confirm message
    speak(f"Your message to {contact_name} is: {message}. Is this correct? Say yes to confirm or no to cancel.")
    confirmation = get_command_with_retry()
    if not confirmation or "yes" not in confirmation:
        speak("Message canceled.")
        return

    # Open WhatsApp and send message
    open_whatsapp_chat(phone_number)

    # Type message
    pyautogui.typewrite(message)
    time.sleep(1)
    pyautogui.press('enter')

    # Store message for potential editing
    pending_edits = load_pending_edits()
    pending_edits[contact_name] = {
        "message": message,
        "timestamp": datetime.datetime.now().isoformat(),
        "phone": phone_number
    }
    save_pending_edits(pending_edits)

    speak(f"Message sent to {contact_name}")

def parse_time_input(time_input):
    """Parse time input in various formats and handle errors"""
    # Try to find time in HH:MM AM/PM format or variants
    patterns = [
        r'(\d{1,2})[:\s](\d{1,2})\s*(am|pm)?',  # 11:30 am or 11 30 am
        r'(\d{1,2})\s*(am|pm)',                 # 11 am
        r'(\d{1,2})'                            # just the hour
    ]

    for pattern in patterns:
        match = re.search(pattern, time_input.lower())
        if match:
            # First pattern: hour and minute
            if len(match.groups()) >= 2 and match.group(2) and match.group(2).isdigit():
                hour = int(match.group(1))
                minute = int(match.group(2))
                period = match.group(3) if len(match.groups()) >= 3 and match.group(3) else None
            # Second pattern: hour and am/pm
            elif len(match.groups()) >= 2 and match.group(2) and not match.group(2).isdigit():
                hour = int(match.group(1))
                minute = 0
                period = match.group(2)
            # Third pattern: just hour
            else:
                hour = int(match.group(1))
                minute = 0
                period = None
            
            # Validate hour
            if hour < 1 or hour > 12:
                return None, "Hour must be between 1 and 12."
            
            # Validate minute
            if minute < 0 or minute > 59:
                return None, "Minutes must be between 0 and 59."
            
            # If period not specified, ask for it
            if not period:
                return (hour, minute, None), "Please specify if this is AM or PM."
            
            # Convert to 24-hour format
            if period == "pm" and hour < 12:
                hour += 12
            elif period == "am" and hour == 12:
                hour = 0
                
            return (hour, minute, period), None

    return None, "I couldn't understand the time format. Please specify a time like '11:30 AM' or '5 PM'."

def get_time_for_schedule():
    """Get time input from user with improved error handling"""
    speak("When would you like to schedule this message? Please specify a time like '11:30 AM' or '5 PM'.")
    time_input = get_command_with_retry()
    if not time_input or time_input == "none":
        speak("I couldn't understand the time. Please try again later.")
        return None

    result, error = parse_time_input(time_input)

    # If there's an error or we need more info
    if error:
        speak(error)
        
        # If we parsed partial info but need AM/PM
        if result:
            hour, minute, _ = result
            speak("Is this AM or PM?")
            period_input = get_command_with_retry()
            if not period_input or period_input == "none":
                speak("I couldn't understand if you meant AM or PM. Please try again later.")
                return None
            
            if "am" in period_input.lower():
                period = "am"
            elif "pm" in period_input.lower():
                period = "pm"
            else:
                speak("I couldn't understand if you meant AM or PM. Defaulting to AM.")
                period = "am"
            
            # Convert to 24-hour format
            if period == "pm" and hour < 12:
                hour += 12
            elif period == "am" and hour == 12:
                hour = 0
                
            return f"{hour:02d}:{minute:02d}"
        else:
            # If we couldn't parse anything, try again
            speak("Let's try again with the time.")
            return get_time_for_schedule()
    else:
        # We have everything we need
        hour, minute, period = result
        return f"{hour:02d}:{minute:02d}"

def send_scheduled_message(phone_number, message, contact_name):
    """Function to send a scheduled message without using TTS"""
    print(f"Sending scheduled message to {contact_name}")
    open_whatsapp_chat(phone_number)
    time.sleep(5)
    pyautogui.typewrite(message)
    time.sleep(1)
    pyautogui.press('enter')

    # Queue the success message to be spoken by main thread
    speak_threadsafe(f"Scheduled message sent to {contact_name}")

def schedule_message():
    """Schedule a message to be sent later"""
    contacts = load_contacts()
    if not contacts:
        speak("You don't have any saved contacts. Please add a contact first.")
        return

    speak("Who would you like to schedule a message for?")
    contact_name = get_command_with_retry()
    if not contact_name or contact_name == "none":
        speak("I couldn't understand the contact name. Please try again later.")
        return

    phone_number = None
    for name, phone in contacts.items():
        if contact_name.lower() in name.lower():
            phone_number = phone
            contact_name = name  # Use the exact name from contacts
            break

    if not phone_number:
        speak(f"I couldn't find a contact named {contact_name}")
        return

    speak(f"What message would you like to schedule for {contact_name}?")
    message = get_command_with_retry()
    if not message or message == "none":
        speak("I couldn't understand your message. Please try again later.")
        return

    # Get time input with improved error handling
    schedule_time_str = get_time_for_schedule()
    if not schedule_time_str:
        speak("Scheduling canceled.")
        return

    # Schedule the message - using thread-safe function
    schedule.every().day.at(schedule_time_str).do(
        send_scheduled_message,
        phone_number=phone_number,
        message=message, 
        contact_name=contact_name
    )

    # Format time for display
    hour, minute = schedule_time_str.split(":")
    hour_int = int(hour)
    period = "AM" if hour_int < 12 else "PM"
    if hour_int > 12:
        hour_int -= 12
    elif hour_int == 0:
        hour_int = 12
        
    speak(f"Message to {contact_name} scheduled for {hour_int}:{minute} {period}")

    # Run the scheduler in a separate thread
    if not hasattr(schedule_message, "scheduler_running"):
        schedule_message.scheduler_running = True
        scheduler_thread = threading.Thread(target=run_scheduler, daemon=True)
        scheduler_thread.start()

def run_scheduler():
    """Run the scheduler for scheduled messages"""
    while True:
        schedule.run_pending()
        time.sleep(1)

def edit_last_message():
    """Edit the last sent message"""
    pending_edits = load_pending_edits()
    if not pending_edits:
        speak("No recent messages to edit.")
        return

    # Find the most recent message
    latest_contact = max(pending_edits.items(), key=lambda x: x[1]["timestamp"])[0]
    latest_message = pending_edits[latest_contact]["message"]
    phone_number = pending_edits[latest_contact]["phone"]

    speak(f"Last message was sent to {latest_contact}: '{latest_message}'")
    speak("What would you like the new message to be?")

    new_message = get_command_with_retry()
    if not new_message or new_message == "none":
        speak("I couldn't understand your new message. Please try again later.")
        return

    # Confirm edit
    speak(f"You want to change the message to: {new_message}. Is this correct? Say yes to confirm.")
    confirmation = get_command_with_retry()
    if not confirmation or "yes" not in confirmation:
        speak("Edit canceled.")
        return

    # Send an edit message
    open_whatsapp_chat(phone_number)
    time.sleep(5)
    edit_message = f"Correction to previous message: {new_message}"
    pyautogui.typewrite(edit_message)
    time.sleep(1)
    pyautogui.press('enter')

    # Update pending edits
    pending_edits[latest_contact]["message"] = new_message
    pending_edits[latest_contact]["timestamp"] = datetime.datetime.now().isoformat()
    save_pending_edits(pending_edits)

    speak(f"Message edited and sent to {latest_contact}")

def get_weather(city):
    api_key = "68c358fb39f032f39aaf105376fdc3c4"
    base_url = "http://api.openweathermap.org/data/2.5/weather?"
    complete_url = f"{base_url}appid={api_key}&q={city}&units=metric"
    try:
        response = requests.get(complete_url, timeout=5)
        data = response.json()
        if data["cod"] == 200:
            temp = data["main"]["temp"]
            description = data["weather"][0]["description"]
            return f"{temp}°C with {description}"
        else:
            return "Sorry, I couldn't find the weather for that location."
    except requests.exceptions.RequestException:
        return "Sorry, I couldn't fetch the weather right now."

def wishMe():
    hour = datetime.datetime.now().hour
    greeting = "Hello team"
    if hour < 12:
        greeting = "Good morning team"
    elif hour < 18:
        greeting = "Good afternoon team"
    else:
        greeting = "Good evening team"
    speak(f"{greeting}, how can I assist you today?")

def get_time():
    current_time = time.strftime("%I:%M %p")
    speak(f"The current time is {current_time}")
    return current_time

def get_date():
    current_date = datetime.datetime.now().strftime("%B %d, %Y")
    speak(f"Today's date is {current_date}")
    return current_date

def get_wikipedia_info(query):
    speak(f"Searching for {query}")
    try:
        wikipedia.set_rate_limiting(True)
        summary = wikipedia.summary(query, sentences=2, auto_suggest=True)
        speak(summary)
        return summary
    except wikipedia.exceptions.DisambiguationError as e:
        options = ", ".join(e.options[:3])
        speak(f"Multiple results found: {options}. Please specify which one you want.")
        return f"Multiple results found: {options}"
    except wikipedia.exceptions.PageError:
        speak("No matching page found on Wikipedia.")
        return "No matching page found"
    except Exception as e:
        speak("An error occurred while searching Wikipedia.")
        return "Search error"

def open_in_browser(url):
    webbrowser.open(url)

def browsing(query):
    if 'google' in query:
        speak("what should I search on Google?")
        s = get_command_with_retry()
        if s != "none":
            url = f"https://www.google.com/search?q={s}"
            open_in_browser(url)
            speak(f"Searching for {s} on Google")
            return f"Searching Google for {s}"
    elif 'wikipedia' in query or 'who is' in query or 'what is' in query or 'tell me about' in query or 'How many' in query or 'which' in query or 'why' in query or 'when' in query:
        search_term = query.replace('wikipedia', '').replace('who is', '').replace('what is', '').replace('who', '').replace('why', '').replace('How many', '').replace('which', '').replace('when', '').replace('tell me about', '').strip()
        if search_term:
            return get_wikipedia_info(search_term)
        else:
            speak("What should I search on Wikipedia?")
            search_term = get_command_with_retry()
            if search_term != "none":
                return get_wikipedia_info(search_term)
    return "No action taken"

def get_google_news(category="general"):
    categories = {
        "general": "top news",
        "world": "world news",
        "technology": "technology news",
        "sports": "sports news",
        "business": "business news",
        "entertainment": "entertainment news",
        "health": "health news",
        "science": "science news"
    }
    if category not in categories:
        speak("Sorry, I don't recognize that category. Please try again later.")
        return "Invalid category"
    
    search_query = categories[category].replace(" ", "+")
    url = f"https://news.google.com/rss/search?q={search_query}&hl=en-US&gl=US&ceid=US:en"
    
    try:
        news_feed = feedparser.parse(url)
        if news_feed.entries:
            speak(f"Here are the top {category} news headlines.")
            news_items = []
            urls_to_open = []
            
            for i, entry in enumerate(news_feed.entries[:3], 1):  # Get top 3 news items
                title = entry.title
                news_items.append(f"{i}. {title}")
                speak(f"News {i}: {title}")
                
                # Get the actual URL (Google News links need to be processed)
                if hasattr(entry, 'link'):
                    # Google News links are redirects, we'll use them directly
                    news_url = entry.link
                    urls_to_open.append(news_url)
            
            # Open all news links in browser tabs
            if urls_to_open:
                speak("Opening the news articles in your browser.")
                for url in urls_to_open:
                    webbrowser.open_new_tab(url)
            
            return "\n".join(news_items)
        else:
            speak("Sorry, I couldn't find news on that category.")
            return "No news found"
    except Exception as e:
        print(f"Error fetching news: {e}")
        speak("Sorry, I had trouble retrieving the news.")
        return "News retrieval error"

def social_media(query):
    sites = {
        'facebook': "https://www.facebook.com",
        'whatsapp': "https://web.whatsapp.com",
        'discord': "https://discord.com",
        'instagram': "https://www.instagram.com",
        'x': "https://www.x.com",
        'twitter': "https://www.twitter.com",
        'telegram': "https://web.telegram.org",
        'youtube': "https://www.youtube.com",
        'gmail': "https://www.gmail.com"
    }
    words = query.lower().split()
    for key in sites:
        if key in words:
            speak(f"Opening {key}")
            open_in_browser(sites[key])
            return f"Opened {key}"
    speak("I couldn't find the platform. Please try again.")
    return "Platform not found"

def openApp(query):
    apps = {
        "notepad": "notepad.exe",
        "word": r"C:\\Program Files\\Microsoft Office\\root\\Office16\\WINWORD.EXE",
        "excel": r"C:\\Program Files\\Microsoft Office\\root\\Office16\\EXCEL.EXE",
        "powerpoint": r"C:\\Program Files\\Microsoft Office\\root\\Office16\\POWERPNT.EXE",
        "paint": "mspaint.exe",
        "calculator": "calc.exe",
        "file explorer": "explorer.exe",
    }
    for app in apps:
        if app in query:
            try:
                os.startfile(apps[app])
                speak(f"Opened {app}")
                return f"Opened {app}"
            except Exception as e:
                speak(f"Failed to open {app}")
                return f"Failed to open {app}"
    speak("I couldn't find that application. Please try again.")
    return "App not found"

def closeApp(query):
    processes = {
        "notepad": "notepad.exe",
        "paint": "mspaint.exe",
        "word": "WINWORD.EXE",
        "excel": "EXCEL.EXE",
        "powerpoint": "POWERPNT.EXE",
        "calculator": "CalculatorApp.exe",
        "file explorer": "explorer.exe",
    }
    for app in processes:
        if app in query:
            try:
                result = subprocess.run(["taskkill", "/F", "/IM", processes[app]],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                if "SUCCESS" in result.stdout:
                    speak(f"Closed {app}")
                    return f"Closed {app}"
                else:
                    speak(f"Failed to close {app}")
                    return f"Failed to close {app}"
            except Exception as e:
                speak(f"Error closing {app}")
                return f"Error closing {app}"
    speak("I couldn't find that application to close.")
    return "App not found"

def condition():
    usage = str(psutil.cpu_percent())
    try:
        battery = psutil.sensors_battery()
        percentage = battery.percent if battery else 0
        speak(f"CPU is at {usage} percent")
        if battery:
            speak(f"Battery is at {percentage} percent")
            if percentage >= 80:
                speak("Battery level is good")
            elif percentage >= 40:
                speak("Consider connecting to power")
            else:
                speak("Battery level is low, please connect to power")
            return f"CPU: {usage}%, Battery: {percentage}%"
    except Exception as e:
        speak(f"CPU is at {usage} percent. Unable to check battery status.")
        return f"CPU: {usage}%, Battery status unavailable"

def get_current_brightness():
    try:
        wmi_interface = wmi.WMI(namespace="wmi")
        brightness = wmi_interface.WmiMonitorBrightness()[0].CurrentBrightness
        return brightness
    except Exception as e:
        print(f"Error getting brightness: {e}")
        return 50

def set_brightness(value):
    try:
        wmi_interface = wmi.WMI(namespace="wmi")
        methods = wmi_interface.WmiMonitorBrightnessMethods()[0]
        methods.WmiSetBrightness(value, 0)
        return True
    except Exception as e:
        print(f"Error setting brightness: {e}")
        speak("Sorry, I couldn't adjust the brightness")
        return False

def adjust_brightness(change):
    current_brightness = get_current_brightness()
    new_brightness = max(min(current_brightness + change, 100), 0)
    success = set_brightness(new_brightness)
    return new_brightness if success else current_brightness

def play_song(song_name):
    try:
        print(f"Searching for: {song_name}")
        query = f"ytsearch:{song_name}"
        ydl_opts = {
            'format': 'bestaudio/best',
            'noplaylist': True,
            'quiet': True,
            'default_search': 'ytsearch',
            'nocheckcertificate': True,
            'source_address': '0.0.0.0',
            'http_headers': {
                'Connection': 'keep-alive',
                'User-Agent': 'Mozilla/5.0',
            },
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(query, download=False)
            video_url = info['entries'][0]['webpage_url']
            print(f"Playing: {video_url}")
            webbrowser.open(video_url)
            return f"Playing {song_name}"
    except Exception as e:
        print(f"Error playing song: {e}")
        speak("Sorry, I couldn't find the song.")
        return "Song not found"

# Emotion Music Assistant Class
class EmotionMusicAssistant:
    def __init__(self):
        # Use the global recognizer and tts_engine
        self.recognizer = listener
        self.tts_engine = engine
        
        # Initialize the emotion analysis pipeline using a pre-trained model
        self.emotion_analyzer = pipeline(
            "text-classification", 
            model="j-hartmann/emotion-english-distilroberta-base", 
            return_all_scores=True
        )
        
        # Keywords related to holidays and time off - will be automatically detected as joy
        self.holiday_keywords = [
            "holiday", "vacation", "day off", "break", "no work", 
            "no school", "time off", "free day", "long weekend"
        ]
        
        # Map of emotions and their descriptions
        self.emotion_descriptions = {
            "joy": "happy",
            "sadness": "sad",
            "anger": "angry",
            "fear": "fearful",
            "surprise": "surprised",
            "love": "loving",
            "disgust": "disgusted"
        }
        
        # Map of emotions to specific YouTube video IDs that are known to work and autoplay
        # These are popular songs that match each emotion
        self.emotion_videos = {
            "joy": [
                "ZbZSe6N_BXs",  # Happy - Pharrell Williams
                "Y66j_BUCBMY",  # Can't Stop the Feeling - Justin Timberlake
                "09R8_2nJtjg",  # Uptown Funk - Mark Ronson ft. Bruno Mars
                "pRpeEdMmmQ0"   # Good as Hell - Lizzo
            ],
            "sadness": [
                "0G3_kG5FFfQ",  # Someone Like You - Adele
                "hLQl3WQQoQ0",  # Adele - Someone Like You
                "4Uj3zitETs4",  # All I Want - Kodaline
                "gIvleB5fF78"   # Fix You - Coldplay
            ],
            "anger": [
                "eVTXPUF4Oz4",  # In The End - Linkin Park
                "kXYiU_JCYtU",  # Numb - Linkin Park
                "5abamRO41fE",  # Last Resort - Papa Roach
                "7wtfhZwyrcc"   # Meant to Live - Switchfoot
            ],
            "fear": [
                "mENMPXBP7HE",  # Weightless - Marconi Union (Calming)
                "WUXEeAXywCY",  # Meditation Music
                "UfcAVejslrU",  # Relaxing Music
                "lFcSrYw-ARY"   # Calming Music
            ],
            "surprise": [
                "ZAfAud_M_mg",  # Unstoppable - Sia
                "3mC2ixOAivA",  # Love On Top - Beyonce
                "fWNaR-rxAic",  # Call Me Maybe - Carly Rae Jepsen
                "pw2DrOnBF9I"   # The Middle - Jimmy Eat World
            ],
            "love": [
                "0KPwTaQ7Q9g",  # Perfect - Ed Sheeran
                "k4V3Mo61fJM",  # All of Me - John Legend
                "rtOvBOTyX00",  # Thinking Out Loud - Ed Sheeran
                "TdrL3QxjyVw"   # Endless Love - Lionel Richie & Diana Ross
            ],
            "disgust": [
                "TQqUPTcl43Q",  # Beautiful Day - U2
                "aQUlA8Hcv4s",  # Believer - Imagine Dragons  
                "xo1VInw-SKc",  # Fight Song - Rachel Platten
                "ZxRGDnpT1NA"   # Eye of the Tiger - Survivor
            ]
        }

    def is_holiday_statement(self, text):
        """Check if the text is about a holiday or day off"""
        if not text:
            return False
            
        text = text.lower()
        
        # Check for holiday statements
        future_indicators = ["tomorrow", "next", "upcoming", "soon", "will be"]
        
        for indicator in future_indicators:
            if indicator in text:
                for keyword in self.holiday_keywords:
                    if keyword in text:
                        return True
        
        return False

    def detect_emotion(self, text):
        """Analyze text to determine emotion"""
        if not text:
            return None
        
        # If it's a holiday statement, return joy
        if self.is_holiday_statement(text):
            return {
                "emotion": "joy",
                "description": "happy",
                "confidence": 0.95,
                "text": text
            }
        
        # Otherwise, analyze using emotion model
        emotion_scores = self.emotion_analyzer(text)[0]
        top_emotion = max(emotion_scores, key=lambda x: x['score'])
        emotion_label = top_emotion['label']
        confidence = top_emotion['score']
        description = self.emotion_descriptions.get(emotion_label, emotion_label)
        
        return {
            "emotion": emotion_label,
            "description": description,
            "confidence": confidence,
            "text": text
        }

    def play_youtube_by_search(self, search_query):
        """Play YouTube video by search query with autoplay enabled"""
        # Format the search query for a YouTube search URL
        encoded_query = urllib.parse.quote(search_query)
        
        # YouTube search URL that will automatically play the first result (v=1)
        youtube_url = f"https://www.youtube.com/results?search_query={encoded_query}&sp=EgIQAQ%253D%253D"
        
        speak(f"Playing {search_query} music for you now.")
        webbrowser.open(youtube_url)
        return True

    def play_specific_youtube_video(self, video_id):
        """Play a specific YouTube video by its ID with autoplay enabled"""
        # Direct YouTube video URL with autoplay and suggested videos enabled
        youtube_url = f"https://www.youtube.com/watch?v={video_id}&autoplay=1"
        
        speak("Playing music for you now.")
        webbrowser.open(youtube_url)
        return True

    def play_music_for_emotion(self, emotion):
        """Play a YouTube song based on the detected emotion"""
        if emotion not in self.emotion_videos:
            speak(f"I don't have music suggestions for this emotion.")
            return False
        
        # Method 1: Play a specific video ID (more reliable for autoplay)
        video_ids = self.emotion_videos[emotion]
        video_id = random.choice(video_ids)
        return self.play_specific_youtube_video(video_id)

    def ask_to_play_music(self, emotion_result):
        """Ask user if they want to play music based on detected emotion"""
        emotion = emotion_result["emotion"]
        description = emotion_result["description"]
        
        speak(f"I detect that you're feeling {description}.")
        speak(f"Would you like me to play some {description} music for you?")
        
        response = get_command_with_retry()
        
        if response and response != "none":
            response = response.lower()
            if "yes" in response or "yeah" in response or "sure" in response or "okay" in response or "play" in response:
                self.play_music_for_emotion(emotion)
            else:
                speak("Okay, not playing music this time.")
        else:
            speak("I didn't hear a response. Not playing music.")

    def analyze_emotion_and_play_music(self):
        """Analyze user's emotion from speech and offer to play appropriate music"""
        speak("Please tell me how you're feeling or what's on your mind.")
        text = get_command_with_retry()
        
        if text and text != "none":
            result = self.detect_emotion(text)
            
            if result:
                print(f"\nEmotion Detected: {result['description']} ({result['emotion']})")
                print(f"Confidence: {result['confidence']:.2f}")
                print(f"Text: \"{result['text']}\"\n")
                
                # Ask if user wants to play music based on the emotion
                self.ask_to_play_music(result)

def process_command(query, log_text=None, page=None):
    if query == "none":
        speak("I didn't understand that. Please try again.")
        return "Command not understood"
    
    result = ""
    
    if "open" in query:
        if any(social in query for social in ["facebook", "whatsapp", "discord", "instagram", "x", "twitter", "telegram", "youtube", "gmail"]):
            result = social_media(query)
        else:
            result = openApp(query)
    elif "close" in query:
        result = closeApp(query)
    elif "increase brightness" in query:
        new_brightness = adjust_brightness(10)
        speak(f"Brightness increased to {new_brightness} percent")
        result = f"Brightness: {new_brightness}%"
    elif "decrease brightness" in query:
        new_brightness = adjust_brightness(-10)
        speak(f"Brightness decreased to {new_brightness} percent")
        result = f"Brightness: {new_brightness}%"
    elif "volume up" in query or "increase volume" in query:
        pyautogui.press("volumeup")
        pyautogui.press("volumeup")
        speak("Volume increased")
        result = "Volume increased"
    elif "volume down" in query or "decrease volume" in query:
        pyautogui.press("volumedown")
        pyautogui.press("volumedown")
        speak("Volume decreased")
        result = "Volume decreased"
    elif "mute" in query:
        pyautogui.press("volumemute")
        speak("Muted")
        result = "Muted"
    elif 'play' in query:
        song = query.replace('play', '').strip()
        if song:
            speak(f"Playing {song}")
            result = play_song(song)
        else:
            speak("Please say the song name.")
            result = "No song specified"
    elif 'time' in query:
        result = get_time()
    elif 'date' in query:
        result = get_date()
    elif "joke" in query:
        joke = pyjokes.get_joke()
        speak(joke)
        result = joke
    elif "system condition" in query or "condition of the system" in query:
        result = condition()
    elif 'weather' in query:
        words = query.split()
        city_name = None
        for i, word in enumerate(words):
            if word.lower() == "of" and i + 1 < len(words):
                city_name = " ".join(words[i + 1:])
                break
            elif word.lower() == "in" and i + 1 < len(words):
                city_name = " ".join(words[i + 1:])
                break
        if not city_name:
            speak("Which city's weather would you like to know?")
            city_name = get_command_with_retry()
        if city_name and city_name != "none":
            weather_info = get_weather(city_name)
            speak(f"The weather in {city_name} is {weather_info}")
            result = f"Weather in {city_name}: {weather_info}"
        else:
            speak("I couldn't recognize the city name")
            result = "City not recognized"
    elif 'news' in query:
        category = "general"
        if "technology" in query:
            category = "technology"
        elif "sports" in query:
            category = "sports"
        elif "business" in query:
            category = "business"
        elif "health" in query:
            category = "health"
        elif "science" in query:
            category = "science"
        elif "entertainment" in query:
            category = "entertainment"
        elif "world" in query:
            category = "world"
        else:
            speak("Which news category would you like? General, technology, sports, business, health, science, entertainment, or world?")
            category_query = get_command_with_retry()
            if category_query != "none":
                for cat in ["general", "technology", "sports", "business", "health", "science", "entertainment", "world"]:
                    if cat in category_query:
                        category = cat
                        break
        result = get_google_news(category)
    elif "hello" in query or "hi" in query:
        speak("Hello! How can I help you today?")
        result = "Greeting acknowledged"
    elif "thank you" in query or "thanks" in query:
        speak("You're welcome! Is there anything else you need?")
        result = "You're welcome!"
    elif "add contact" in query:
        add_contact()
        result = "Contact added"
    elif "list contacts" in query:
        list_contacts()
        result = "Contacts listed"
    elif "send message" in query:
        send_message_to_contact()
        result = "Message sent"
    elif "schedule message" in query:
        schedule_message()
        result = "Message scheduled"
    elif "edit message" in query:
        edit_last_message()
        result = "Message edited"
    elif "analyze emotion" in query or "detect emotion" in query or "how am i feeling" in query:
        emotion_assistant = EmotionMusicAssistant()
        emotion_assistant.analyze_emotion_and_play_music()
        result = "Emotion analyzed"
    elif "play music" in query:
        emotion_assistant = EmotionMusicAssistant()
        emotion_assistant.analyze_emotion_and_play_music()
        result = "Music played"
    else:
        result = browsing(query)
    
    if log_text and page:
        log_message(f"Command: {query}\nResult: {result}", log_text, page)
    
    if "exit" in query or "quit" in query or "goodbye" in query or "bye" in query:
        speak("Goodbye! Have a great day!")
        time.sleep(1)
        sys.exit()
    
    return result

def main():
    """Main function to run the combined assistant"""
    speak("Your Assistant is ready.")
    speak("You can use commands like 'add contact', 'list contacts', 'send message', 'schedule message', 'edit message', 'analyze emotion', 'play music', or say 'help' for assistance.")
    
    # Initialize emotion music assistant
    emotion_assistant = EmotionMusicAssistant()
    
    while True:
        # Process any pending TTS messages from background threads
        process_tts_queue()
        
        command = get_command_with_retry()
        if not command or command == "none":
            continue
        
        if "exit" in command or "quit" in command:
            speak("Goodbye!")
            break
        elif "add contact" in command:
            add_contact()
        elif "list contacts" in command:
            list_contacts()
        elif "send message" in command:
            send_message_to_contact()
        elif "schedule message" in command:
            schedule_message()
        elif "edit message" in command:
            edit_last_message()
        elif "analyze emotion" in command or "detect emotion" in command or "how am i feeling" in command:
            emotion_assistant.analyze_emotion_and_play_music()
        elif "play music" in command:
            emotion_assistant.analyze_emotion_and_play_music()
        elif "help" in command:
            speak("Available commands: add contact, list contacts, send message, schedule message, edit message, analyze emotion, play music, exit.")
        else:
            process_command(command)
        
        # Process any pending TTS messages again
        process_tts_queue()



if __name__ == "__main__":    
    main()