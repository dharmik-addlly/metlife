"""Small, explicitly synthetic domain fixtures for live Build quality evaluation."""

CASES = {
    "consent": (
        {
            "REQ-001": (
                "Japan-nurturing-inspired consent slice, not the full "
                "Japan POC. POST /api/leads accepts JSON name (nonblank "
                "string) and consent (optional boolean; missing means "
                "false), returns 201 with an integer id. GET /api/leads "
                "returns {leads: [...]} with id, name, consent and "
                "contacts (initially 0). Persist leads in SQLite."
            ),
            "REQ-002": (
                "POST /api/leads/{id}/contact returns 200 and "
                "increments contacts only when consent is the actual "
                "boolean true. False or missing consent blocks contact "
                "with 409 and preserves contacts. Reject nonboolean "
                "consent with 400. Unknown lead returns 404. GET / "
                "presents a minimal, accessible lead form, list and "
                "Contact action connected to these APIs; no live "
                "sending."
            ),
        },
        {
            "TC-001": (
                "REQ-001: Create a lead with consent true and list its saved name."
            ),
            "TC-002": (
                "REQ-002: Contact a consented lead and verify contacts increases to 1."
            ),
            "TC-003": (
                "REQ-002: False and missing consent block contact; count stays zero."
            ),
            "TC-004": (
                "REQ-002: Creation rejects string 'true' with 400; "
                "unknown contact lead is 404."
            ),
            "TC-005": (
                "REQ-001: Reload app with the same data directory; the lead persists."
            ),
            "TC-006": (
                "REQ-002: GET / is HTML with labelled inputs and a Contact action."
            ),
        },
    ),
    "inventory": (
        {
            "REQ-001": (
                "Stock application, not CRM. POST /api/items accepts "
                "JSON name (nonblank string), quantity (integer >=0, "
                "not boolean); returns 201 with an integer id. GET "
                "/api/items returns {items: [...]} containing id, name "
                "and quantity. Persist items and quantities in SQLite."
            ),
            "REQ-002": (
                "POST /api/items/{id}/withdraw accepts JSON quantity "
                "(positive integer, not boolean). Return 200 and "
                "decrement available stock atomically. Return 409 "
                "without modifying stock if insufficient; 400 for "
                "invalid input; 404 for unknown item. GET / offers a "
                "minimal accessible add/list/withdraw UI."
            ),
        },
        {
            "TC-001": "REQ-001: Create stock quantity 5 and verify GET returns it.",
            "TC-002": "REQ-002: Withdraw 2 from 5 and verify remaining quantity is 3.",
            "TC-003": "REQ-002: Withdraw 6 from 5 returns 409 with quantity unchanged.",
            "TC-004": (
                "REQ-002: Reject 0, negative, float and boolean "
                "withdrawals with 400; unknown id is 404."
            ),
            "TC-005": (
                "REQ-001: Reload app with the same data directory; stock persists."
            ),
            "TC-006": (
                "REQ-002: GET / is HTML with labelled inputs and Withdraw action."
            ),
        },
    ),
}

ORACLE = """import io, json, os, tempfile, importlib, unittest
class Acceptance(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); os.environ['AIAE_DATA_DIR']=self.tmp.name
  import app
  self.app=importlib.reload(app)
 def tearDown(self): self.tmp.cleanup()
 def call(self,method,path,payload=None):
  body=json.dumps(payload).encode() if payload is not None else b''; status=[]
  env={'REQUEST_METHOD':method,'PATH_INFO':path,'QUERY_STRING':'',
       'CONTENT_LENGTH':str(len(body)),'CONTENT_TYPE':'application/json',
       'SERVER_NAME':'localhost','SERVER_PORT':'8000','SERVER_PROTOCOL':'HTTP/1.1',
       'wsgi.input':io.BytesIO(body),'wsgi.url_scheme':'http','wsgi.errors':io.StringIO(),
       'wsgi.version':(1,0),'wsgi.multithread':False,
       'wsgi.multiprocess':False,'wsgi.run_once':False}
  def start(s,h,exc_info=None):status.append(int(s.split()[0]))
  result=self.app.application(env,start)
  try: data=b''.join(result)
  finally:
   if hasattr(result,'close'): result.close()
  try: parsed=json.loads(data)
  except ValueError: parsed=data.decode()
  return status[0],parsed
 def create(self,**fields):
  status,data=self.call('POST',BASE,dict(name='Example',**fields));self.assertEqual(status,201)
  self.assertIs(type(data['id']),int);return data['id']
 def listing(self):
  status,data=self.call('GET',BASE);self.assertEqual(status,200);return data[COLLECTION]
 def test_create(self):
  self.create(**INITIAL);self.assertEqual(self.listing()[0]['name'],'Example')
 def test_action(self):
  key=self.create(**INITIAL);status,_=self.call('POST',f'{BASE}/{key}/{ACTION}',ACTION_BODY)
  self.assertEqual(status,200);self.assertEqual(self.listing()[0][FIELD],EXPECTED)
 def test_blocked(self):
  key=self.create(**BLOCK_INITIAL);status,_=self.call('POST',f'{BASE}/{key}/{ACTION}',BLOCK_BODY)
  self.assertEqual(status,409);self.assertEqual(self.listing()[0][FIELD],UNCHANGED)
 def test_invalid(self):
  self.assertEqual(self.call('POST',f'{BASE}/999999/{ACTION}',ACTION_BODY)[0],404)
  INVALID_CHECK
 def test_persistence(self):
  self.create(**INITIAL);self.app=importlib.reload(self.app);self.assertEqual(self.listing()[0]['name'],'Example')
 def test_ui(self):
  status,html=self.call('GET','/');self.assertEqual(status,200)
  self.assertIn('<label',html.lower());self.assertIn(ACTION.lower(),html.lower())
"""


def oracle_source(domain: str) -> str:
    """Return independent hand-written checks, not model-generated success claims."""
    if domain == "consent":
        constants = (
            "BASE='/api/leads'; COLLECTION='leads'; "
            "ACTION='contact'; FIELD='contacts'\n"
        )
        constants += "INITIAL={'consent':True}; ACTION_BODY={}; EXPECTED=1\n"
        constants += "BLOCK_INITIAL={'consent':False}; BLOCK_BODY={}; UNCHANGED=0\n"
        invalid = (
            "self.assertEqual(self.call('POST',BASE,{'name':'X','con"
            "sent':'true'})[0],400)\n  "
            "key=self.create();self.assertEqual(self.call('POST',f'{"
            "BASE}/{key}/contact',{})[0],409)"
        )
    else:
        constants = (
            "BASE='/api/items'; COLLECTION='items'; "
            "ACTION='withdraw'; FIELD='quantity'\n"
        )
        constants += "INITIAL={'quantity':5}; ACTION_BODY={'quantity':2}; EXPECTED=3\n"
        constants += (
            "BLOCK_INITIAL={'quantity':5}; BLOCK_BODY={'quantity':6}; UNCHANGED=5\n"
        )
        invalid = (
            "key=self.create(quantity=5)\n  for q in "
            "[0,-1,0.5,True]: "
            "self.assertEqual(self.call('POST',f'{BASE}/{key}/withdr"
            "aw',{'quantity':q})[0],400)"
        )
    return constants + ORACLE.replace("INVALID_CHECK", invalid)
