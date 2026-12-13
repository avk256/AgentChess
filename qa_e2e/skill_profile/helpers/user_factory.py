from contextlib import contextmanager
from ...pages.trainer import Trainer

@contextmanager
def new_user(browser,url,db):
    ctx=browser.new_context(viewport={'width':1440,'height':900},timezone_id='Europe/Kyiv',accept_downloads=True)
    try:
        t=Trainer(ctx.new_page(),url,db);t.open();t.register();t.tracking(True);yield t
    finally:ctx.close()
