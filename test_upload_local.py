import requests
import sys

def test_upload():
    url = "http://localhost:8000/api/v1/media/upload/"
    
    # Create a dummy image file
    with open("test_image.jpg", "wb") as f:
        f.write(b"\xFF\xD8\xFF\xE0\x00\x10\x4A\x46\x49\x46\x00\x01\x01\x01\x00\x48\x00\x48\x00\x00\xFF\xDB\x00\x43\x00\xFF\xC0\x00\x11\x08\x00\x10\x00\x10\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01\xFF\xC4\x00\x1F\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0A\x0B\xFF\xDA\x00\x0C\x03\x01\x00\x02\x11\x03\x11\x00\x3F\x00\xBF\x00\xFF\xD9")

    print(f"Sending POST request to {url}...")
    
    # We need a teacher token first? 
    # Actually, let's see if we get a 401 Unauthorized log in the server. 
    # That would PROVE the request reached the server.
    
    try:
        files = {'files': ('test_image.jpg', open('test_image.jpg', 'rb'), 'image/jpeg')}
        # No headers = No Auth = Should be 401
        response = requests.post(url, files=files) 
        
        print(f"Response Status: {response.status_code}")
        print(f"Response Body: {response.text}")
        
    except Exception as e:
        print(f"Request Failed: {e}")

if __name__ == "__main__":
    test_upload()
