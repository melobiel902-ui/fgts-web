# simulator.py
import os, re, time, gc
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import TimeoutException, NoAlertPresentException

# ======= Configs =======
CLOSE_BROWSER_DEFAULT = True   # padrão; dentro da função passo a usar: close_browser = headless
AUTO_RETRY_CLICKS = 3

LOGIN_URL = "https://phtech.uy3.com.br/login"
SIM_URL   = "https://phtech.uy3.com.br/ccb/simular"

# ======= Helpers =======
def wait_ready(driver, timeout=30):
    WebDriverWait(driver, timeout).until(
        lambda d: d.execute_script("return document.readyState") == "complete"
    )

def wait_dom_quiet(driver, quiet_ms=1200, timeout=30):
    driver.set_script_timeout(timeout)
    driver.execute_async_script("""
        const quietMs = arguments[0];
        const done = arguments[arguments.length - 1];
        let t=null, fin=false;
        function end(ok=true){ if(!fin){ fin=true; obs.disconnect(); done(ok); } }
        function arm(){ if(t) clearTimeout(t); t=setTimeout(()=>end(true), quietMs); }
        const obs=new MutationObserver(()=>arm());
        try{ obs.observe(document,{subtree:true,childList:true,attributes:true,characterData:true}); }
        catch(e){ return done(false); }
        arm(); setTimeout(()=>end(false), %d*1000);
    """ % timeout, quiet_ms)

def wait_until_home_loaded(driver, timeout=45):
    WebDriverWait(driver, timeout).until(
        lambda d: "/login" not in d.current_url and "phtech.uy3.com.br" in d.current_url
    )
    wait_ready(driver, timeout)
    wait_dom_quiet(driver, 1200, timeout)

def select_mui_autocomplete_by_label(driver, label_text, query, option_text_contains=None, timeout=30):
    w = WebDriverWait(driver, timeout)
    inp = w.until(EC.element_to_be_clickable(
        (By.XPATH, f"//label[contains(normalize-space(),'{label_text}')]/following::input[@type='text'][1]")
    ))
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", inp)
    inp.click()
    try: inp.clear()
    except: pass
    if query: inp.send_keys(query)
    w.until(EC.presence_of_element_located((By.XPATH, "//ul[@role='listbox']")))
    if option_text_contains:
        try:
            opt = w.until(EC.element_to_be_clickable(
                (By.XPATH, f"//ul[@role='listbox']//li[contains(., \"{option_text_contains}\")]")
            ))
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", opt)
            opt.click()
            return
        except TimeoutException:
            pass
    first = w.until(EC.element_to_be_clickable((By.XPATH, "//ul[@role='listbox']//li[1]")))
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", first)
    first.click()

def parse_brl(valor_txt: str) -> float:
    if not valor_txt:
        return 0.0
    s = re.sub(r"[^\d,\.]", "", valor_txt.strip())
    s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except:
        return 0.0

# ======= Principal =======
def run_simulation(cpf: str, headless=True, chrome_driver_path=None):
    """
    Retorna: {"success": bool, "message": str, "saldo": float?}
    """
    # Credenciais
    FGTS_LOGIN_EMAIL = os.environ.get("FGTS_LOGIN_EMAIL") or ""
    FGTS_LOGIN_PASS  = os.environ.get("FGTS_LOGIN_PASS") or ""
    if not FGTS_LOGIN_EMAIL or not FGTS_LOGIN_PASS:
        return {"success": False, "message": "Credenciais não configuradas (.env)."}

    # CPF
    cpf_digits = re.sub(r"\D", "", cpf or "")
    if len(cpf_digits) != 11:
        return {"success": False, "message": "CPF inválido (11 dígitos)."}

    # Fechar navegador só quando for headless (assim você vê o resultado na tela)
    close_browser = headless if CLOSE_BROWSER_DEFAULT else False

    # Chrome
    chrome_options = Options()
    if headless:
        chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_argument(
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    navegador = None
    try:
        navegador = webdriver.Chrome(options=chrome_options)

        # Login
        navegador.get(LOGIN_URL)
        try: 
            if not headless: navegador.maximize_window()
        except: 
            pass

        wait = WebDriverWait(navegador, 30)
        wait_ready(navegador, 30)
        wait.until(EC.presence_of_element_located((By.ID, "email"))).send_keys(FGTS_LOGIN_EMAIL)
        navegador.find_element(By.ID, "password").send_keys(FGTS_LOGIN_PASS)
        # botão entrar (variações)
        try:
            wait.until(EC.element_to_be_clickable((By.NAME, "login-button"))).click()
        except TimeoutException:
            btns = navegador.find_elements(By.XPATH, "//button[.//span[normalize-space()='Entrar'] or normalize-space()='Entrar']")
            if btns:
                navegador.execute_script("arguments[0].click();", btns[0])
            else:
                return {"success": False, "message": "Botão de login não encontrado."}

        wait_until_home_loaded(navegador, 45)

        # Página simulação
        navegador.get(SIM_URL)
        wait_ready(navegador, 30)
        wait_dom_quiet(navegador, 1200, 30)

        # Correspondente (quando existir)
        try:
            corr_inp = WebDriverWait(navegador, 20).until(
                EC.element_to_be_clickable((By.XPATH,
                    "//label[contains(normalize-space(),'Correspondente')]/following::input[@type='text'][1]"))
            )
            navegador.execute_script("arguments[0].scrollIntoView({block:'center'});", corr_inp)
            corr_inp.click()
            try: corr_inp.clear()
            except: pass
            corr_inp.send_keys("PH")
            try:
                opt = WebDriverWait(navegador, 10).until(
                    EC.element_to_be_clickable((By.XPATH, "//ul[@role='listbox']//li[contains(., 'PH Tech (PH Negócios)')]"))
                )
                navegador.execute_script("arguments[0].click();", opt)
            except TimeoutException:
                any_opt = WebDriverWait(navegador, 8).until(
                    EC.element_to_be_clickable((By.XPATH, "//ul[@role='listbox']//li[contains(., 'PH')]"))
                )
                navegador.execute_script("arguments[0].click();", any_opt)
            time.sleep(0.4)
        except TimeoutException:
            pass  # campo pode não existir

        # Produto FGTS
        try:
            select_mui_autocomplete_by_label(navegador, "Produto", "FGTS", "FGTS - FAIXA ÚNICA - NOVO", 30)
        except TimeoutException:
            try:
                select_mui_autocomplete_by_label(navegador, "Produto", "FGTS", "FGTS", 30)
            except Exception:
                pass

        # Esvaziar pop-up de atenção
        DIALOG_ATENCAO = "//div[@role='dialog' and .//*[contains(normalize-space(),'tenção')]]"
        try: WebDriverWait(navegador, 8).until(EC.visibility_of_element_located((By.XPATH, DIALOG_ATENCAO)))
        except TimeoutException: pass
        try: WebDriverWait(navegador, 30).until(EC.invisibility_of_element_located((By.XPATH, DIALOG_ATENCAO)))
        except TimeoutException: pass

        # CPF
        try:
            cpf_input = wait.until(EC.element_to_be_clickable((By.ID, "registrationNumber")))
        except TimeoutException:
            cpf_input = wait.until(EC.element_to_be_clickable((
                By.XPATH, "//label[normalize-space()='CPF']/following::input[@type='text'][1]"
            )))
        navegador.execute_script("arguments[0].scrollIntoView({block:'center'});", cpf_input)
        cpf_input.click()
        cpf_input.send_keys(Keys.CONTROL, "a")
        cpf_input.send_keys(Keys.DELETE)
        cpf_input.send_keys(cpf_digits)
        cpf_input.send_keys(Keys.TAB)
        WebDriverWait(navegador, 10).until(
            lambda d: re.fullmatch(r"\d{3}\.\d{3}\.\d{3}-\d{2}", cpf_input.get_attribute("value") or "")
        )

        # Simular (com retentativas)
        def clicar_simular_retentativas(max_tries=AUTO_RETRY_CLICKS):
            for _ in range(max_tries):
                btn = wait.until(EC.element_to_be_clickable((
                    By.XPATH, "//button[.//span[normalize-space()='Simular'] or normalize-space()='Simular']"
                )))
                navegador.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                btn.click()
                time.sleep(0.8)
                # Alerta JS
                try:
                    alert = navegador.switch_to.alert
                    txt = (alert.text or "")
                    alert.accept()
                    if "Simular" in txt:
                        time.sleep(0.6); continue
                except NoAlertPresentException:
                    pass
                # Diálogo interno
                dlg = navegador.find_elements(By.XPATH, "//div[@role='dialog']")
                if dlg and "Simular" in (dlg[0].text or ""):
                    try:
                        fechar = navegador.find_element(By.XPATH, "//div[@role='dialog']//button[.//span or text()]")
                        navegador.execute_script("arguments[0].click();", fechar)
                    except Exception:
                        pass
                    time.sleep(0.6); continue
                return True
            return False

        if not clicar_simular_retentativas():
            return {"success": False, "message": "Não foi possível acionar a simulação."}

        # Aguarda processamento (spinner/quiet)
        try:
            wait_dom_quiet(navegador, 1200, 25)
        except Exception:
            pass  # segue adiante

        # ====== Captura robusta do resultado ======
        # 1) tenta input após label
        # 2) tenta span/div após label (alguns temas MUI rendem valor em <div contenteditable=false>)
        # 3) tenta alert/banner
        saldo = 0.0
        alert_text = None

        # janela de até 45s: algo aparecer (campo, banner ou diálogo)
        WebDriverWait(navegador, 45).until(
            lambda d: (
                d.find_elements(By.XPATH, "//label[normalize-space()='Saldo FGTS']/following::input[1]") or
                d.find_elements(By.XPATH, "//label[normalize-space()='Saldo FGTS']/following::*[self::div or self::span][1]") or
                d.find_elements(By.XPATH, "//div[contains(@class,'MuiAlert-message')]") or
                d.find_elements(By.XPATH, "//div[@role='dialog']")
            )
        )

        # 1) input
        els = navegador.find_elements(By.XPATH, "//label[normalize-space()='Saldo FGTS']/following::input[1]")
        if els and (els[0].get_attribute("value") or "").strip():
            saldo_txt = els[0].get_attribute("value").strip()
            saldo = parse_brl(saldo_txt)

        # 2) span/div fallback (quando não é input)
        if saldo <= 0:
            els2 = navegador.find_elements(By.XPATH, "//label[normalize-space()='Saldo FGTS']/following::*[self::div or self::span][1]")
            if els2:
                raw = (els2[0].text or els2[0].get_attribute("innerText") or "").strip()
                saldo = parse_brl(raw)

        # 3) banner/diálogo (mensagens de “sem saldo”, “autorize FGTS” etc.)
        if saldo <= 0:
            alert_banner = navegador.find_elements(By.XPATH, "//div[contains(@class,'MuiAlert-message')]")
            if alert_banner:
                alert_text = (alert_banner[0].text or "").strip()
            else:
                dialog = navegador.find_elements(By.XPATH, "//div[@role='dialog']")
                if dialog:
                    alert_text = (dialog[0].text or "").strip()

        # Resultado
        if saldo > 0:
            msg = f"Saldo FGTS disponível: R$ {saldo:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            return {"success": True, "message": msg, "saldo": saldo}
        else:
            return {"success": False, "message": alert_text or "Sem saldo ou não foi possível identificar o campo de saldo."}

    except TimeoutException as e:
        return {"success": False, "message": f"Tempo esgotado: {e}"}
    except Exception as e:
        return {"success": False, "message": f"Erro geral: {e}"}
    finally:
        try:
            if navegador and close_browser:
                navegador.quit()
        except:
            pass
        gc.collect()
