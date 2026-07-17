### task=t1 attempt=1 verdict=pass
Ran `python3 -c "from html.parser import HTMLParser; HTMLParser().feed(open('artifact/frontend/index.html').read()); print('OK')"` which printed OK, and the file contains the 'Change Request Test' h1 heading, inline CSS in a <style> block, and one <button> element as required.

### task=cr1 attempt=1 verdict=pass
python3 HTMLParser check on artifact/frontend/index.html exited cleanly printing 'OK', and the file contains a second button labeled 'More Info' styled via the same shared button/.btn-row CSS as the existing button.

