"""Test published lessons inside a resizable same-origin frame in Firefox."""
import json
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.common.by import By

root = Path(__file__).parent
routes = json.loads((root / 'qa-routes.json').read_text())
check = (root / 'qa-check.js').read_text()
base = 'https://sssamant21.github.io/data-platform-engineering-tutorials/'
assert len(set(routes)) == len(routes) == 842
import os
routes = routes[int(os.environ["SHARD"])::4]
options = webdriver.FirefoxOptions()
options.add_argument("-headless")
with webdriver.Firefox(options=options) as driver:
    print(driver.capabilities.get('browserName'), driver.capabilities.get('browserVersion'))
    driver.set_page_load_timeout(60)
    driver.get(base)
    driver.execute_script("document.body.replaceChildren();document.body.style='margin:0'")
    failures = []
    for i, route in enumerate(routes):
        for attempt in range(2):
            try:
                driver.switch_to.default_content()
                driver.execute_script("""
                  const frame=document.createElement('iframe')
                  frame.style='display:block;border:0;width:1440px;height:960px'
                  frame.src=arguments[0]
                  document.body.replaceChildren(frame)
                """,base+route)
                frame = driver.find_element(By.TAG_NAME, 'iframe')
                for width in (1440,390):
                    if width==390:
                        driver.switch_to.default_content()
                        driver.execute_script("arguments[0].style.width='390px'", frame)
                    driver.switch_to.frame(frame)
                    WebDriverWait(driver, 30, poll_frequency=.15).until(
                        lambda d:d.execute_script("""
                        return document.readyState==='complete' && innerWidth===arguments[0]
                         && !!document.querySelector('.chapter-trail')
                         && !document.querySelector('pre.mermaid')
                        """,width))
                    result = driver.execute_async_script(
                        "const done=arguments[1];("+check+")(arguments[0]).then(done,e=>done([String(e)]))",width==390)
                    if result[0]!=width or result[-1]:
                        raise ValueError(result)
                break
            except Exception as exc:
                if attempt:
                    print('FAILED',route,str(exc)[:350])
                    failures.append(route)
        if i%25==0:print('Checked',i+1,'pages, failures',len(failures))
    print('Firefox completed',len(routes),'pages. Failures',len(failures))
    assert not failures, failures
