import time


class BrowserManager:
    def __init__(self, Headless=False, WindowSize="1440,1000"):
        self.Headless = bool(Headless)
        self.WindowSize = WindowSize
        self.Driver = None

    def Start(self, BaseUrl=""):
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
        except ImportError as Error:
            raise RuntimeError("Selenium is not installed. Run the project launcher to install dependencies.") from Error
        BrowserOptions = Options()
        BrowserOptions.add_argument("--window-size={}".format(self.WindowSize))
        BrowserOptions.set_capability("goog:loggingPrefs", {"browser": "SEVERE"})
        if self.Headless:
            BrowserOptions.add_argument("--headless=new")
        try:
            self.Driver = webdriver.Chrome(options=BrowserOptions)
            self.Driver.implicitly_wait(0)
            if BaseUrl:
                self.Open(BaseUrl)
            return self.Driver
        except Exception:
            self.Close()
            raise

    def Open(self, Url, Timeout=20):
        if not self.Driver:
            self.Start()
        self.Driver.get(Url)
        self.WaitReady(Timeout)
        return self.Driver

    def WaitReady(self, Timeout=20):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as Conditions
        from selenium.webdriver.support.ui import WebDriverWait
        WebDriverWait(self.Driver, Timeout).until(Conditions.presence_of_element_located((By.TAG_NAME, "body")))
        WebDriverWait(self.Driver, Timeout).until(lambda Driver: Driver.execute_script("return document.readyState") in ("interactive", "complete"))
        return self.Driver

    def SelectorScript(self):
        return """(element) => {
            if (!element) return '';
            if (element.id) return '#' + CSS.escape(element.id);
            for (const attribute of ['data-testid', 'data-test', 'name', 'aria-label', 'placeholder']) {
                const value = element.getAttribute(attribute);
                if (value) {
                    const candidate = '[' + attribute + '=' + JSON.stringify(value) + ']';
                    if (document.querySelectorAll(candidate).length === 1) return candidate;
                }
            }
            const parts = [];
            while (element && element.nodeType === 1 && element !== document.body) {
                let part = element.tagName.toLowerCase();
                const classes = [...element.classList].slice(0, 2).map(CSS.escape);
                if (classes.length) part += '.' + classes.join('.');
                const parent = element.parentElement;
                if (parent) {
                    const siblings = [...parent.children].filter(child => child.tagName === element.tagName);
                    if (siblings.length > 1) part += ':nth-of-type(' + (siblings.indexOf(element) + 1) + ')';
                }
                parts.unshift(part); element = element.parentElement;
            }
            return parts.join(' > ');
        }"""

    def MapPage(self):
        if not self.Driver:
            raise RuntimeError("The browser has not been started.")
        Script = """return (() => {
            const selector = %s;
            const visible = element => {
                const style = getComputedStyle(element), box = element.getBoundingClientRect();
                return style.display !== 'none' && style.visibility !== 'hidden' && box.width > 0 && box.height > 0;
            };
            const elements = [...document.querySelectorAll('a,button,input,textarea,select,[role=button],[role=link],[role=tab],[role=switch],[role=checkbox]')]
                .filter(visible).map(element => ({
                    selector: selector(element), tag: element.tagName.toLowerCase(),
                    type: element.type || '', name: element.name || '', id: element.id || '',
                    placeholder: element.getAttribute('placeholder') || '',
                    'aria-label': element.getAttribute('aria-label') || '',
                    role: element.getAttribute('role') || '', disabled: !!element.disabled, readonly: !!element.readOnly,
                    min: element.getAttribute('min') || '', max: element.getAttribute('max') || '',
                    minlength: element.getAttribute('minlength') || '', maxlength: element.getAttribute('maxlength') || '',
                    pattern: element.getAttribute('pattern') || '',
                    required: !!element.required || element.getAttribute('aria-required') === 'true',
                    href: element.href || '',
                    text: (element.innerText || element.getAttribute('aria-label') || element.placeholder || '').trim().slice(0, 120)
                }));
            const forms = [...document.querySelectorAll('form')].map(form => ({
                selector: selector(form), action: form.action || '', method: (form.method || 'get').toUpperCase(),
                fields: [...form.querySelectorAll('input,textarea,select')].map(selector),
                submit_selector: selector(form.querySelector('button[type=submit],input[type=submit],button:not([type])'))
            }));
            const links = [...document.querySelectorAll('a[href]')].map(link => link.href).filter(Boolean);
            return {url: location.href, title: document.title, elements, forms, links,
                headings: [...document.querySelectorAll('h1,h2,h3')].map(item => item.innerText.trim()).filter(Boolean).slice(0, 20),
                html_length: document.documentElement.outerHTML.length};
        })()""" % self.SelectorScript()
        return self.Driver.execute_script(Script)

    def Close(self):
        if self.Driver:
            try:
                self.Driver.quit()
            finally:
                self.Driver = None

    def __enter__(self):
        self.Start()
        return self

    def __exit__(self, ExceptionType, ExceptionValue, Traceback):
        self.Close()
