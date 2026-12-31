"""Match user actions from public messages only. Never interpret tool output as user intent."""
import re

_RECEIPT = re.compile(
    r'(?:我(?:已)?|已)?(?:确认(?:完成|通过|验收(?:通过)?|完毕|结单|结束|无误|没问题|好了)?|验收通过|可以结单|可以关闭工单|本单完成|没问题了|确认收工|结单|#完成|confirmed|approved and complete)',
    re.I,
)
_REQUEST = re.compile(
    r'(?:请(?:你|您)?|需要(?:你|您)|麻烦(?:你|您)?|等待(?:你|您)|等(?:你|您)|由(?:你|您)|还差(?:你|您))'
    r'(?:先|再|手动|亲自|帮我|现在|在[^。！？\n]{1,34}){0,3}'
    r'(?:选(?:择|一个|一下|哪)|决定|做出?选择|拍板|授权|批准|登录|扫码|点击|点一下|点[「“]|同意|放行|输入|填写|上传|提供|回复|给我|补充|操作|切换|接管|解锁|打开|开启|允许|重新登录|完成登录|完成验证|勾选|支付|付款|签字|发送验证码)'
    r'|(?:你|您)(?:想|要|希望|打算|更倾向于?|倾向于?|偏好|准备)?(?:选哪个|选哪一个|选哪种|选择哪|选 A|选A|来决定|需要手动|来拍板)'
    r'|(?:请(?:你|您)?确认|等(?:你|您)确认|需要(?:你|您)确认)(?:是否|后(?:我|再|才能)|一下是否|要不要|才能|选|哪)'
    r'|(?:是否(?:同意|允许|授权|批准|继续|执行|可以|要我|现在)|要不要(?:我|继续)|能否(?:允许|授权)|可以(?:继续|执行|合并|发布|上线|推送|部署)吗)[^。！？\n]{0,60}[？?]'
    r'|(?:请|需要你|等你)[^。！？\n]{0,10}(?:二选一|做决定|做选择|批准|扫码|验证码)'
    r'|(?:需要用户操作|等待用户(?:输入|操作|授权|选择|登录)|需你操作|等待授权|等待审批|需要你的(?:确认|授权|选择|决定|批准))'
    r'|\b(?:please (?:choose|select|sign in|log in|approve|authorize|click|provide|upload|enter)|which (?:option|one) (?:would|do) you|would you like me to|waiting for (?:your|user) (?:input|approval|permission))\b',
    re.I,
)
_NEGATED = re.compile(r'(?:无|无需|不用|不再|不必|不|没有|未|并非|无需再|不再需要|不需要|无需等待|无需你|无需您|不需要你|不需要您)$')


# Descriptions of a control, examples and reported text are not instructions.
# Keep the surrounding words. In 请点击“允许” only the button name is quoted.
_QUOTED = re.compile(r'“[^”\n]*”|「[^」\n]*」|『[^』\n]*』|‘[^’\n]*’|"[^"\n]*"|\x60[^\x60\n]+\x60')
_EXAMPLE = re.compile(r'(?:例如|比如|示例|举例|例子|示范|提示文案|示例文案|example|e\.g\.)[：:，,\s]*$',re.I)
_MODIFIER = re.compile(r'^(?:的(?!是|有|如下)|时(?:候)?(?:[，,、\s]|会|就|才|可|自动|显示|提醒))')
_RESOLVED = re.compile(r'已解决|已完成操作|已经批准|无需操作|不用操作|已取消')


def question(text):
    """Fallback for public prose. Native approval/input events bypass this heuristic."""
    s = re.sub(r'(?s)\x60\x60\x60.*?\x60\x60\x60', '', str(text or '')[-4000:])
    for line in reversed(s.splitlines()):
        line = line.strip(' #*\t-|').replace('**','')
        if not line or line.startswith('>'):
            continue
        # Preserve offsets into the original text, including quoted button labels.
        plain = _QUOTED.sub(lambda q: q[0][0]+' '*(len(q[0])-2)+q[0][-1], line)
        for clause in reversed(list(re.finditer(r'[^。！!]+',plain))):
            words = clause[0]
            for match in _REQUEST.finditer(words):
                before,after = words[:match.start()].rstrip(),words[match.end():].lstrip()
                if _NEGATED.search(before) or _EXAMPLE.search(before) or _MODIFIER.match(after):
                    continue
                if _RESOLVED.search(after):
                    continue
                start = clause.start()+max(0,match.start()-18)
                end = min(clause.end(),clause.start()+match.end()+115)
                return line[start:end]
    return ''


def confirmed(message):
    return bool(_RECEIPT.fullmatch(re.sub(r'[\s。.!！~～]+$', '', message.strip())))


def previous(out):
    if out.get('reply') and out.get('status') in ('idle',None) and not (out.get('pending') or out.get('question') or out.get('acting')):
        return {'ask':out.get('ask',''), 'reply':out.get('reply','')}
    return None


def user(out,q,at,prior=None):
    """A response to an authorization/choice prompt cannot close the ticket."""
    out.pop('pending',None)
    out.pop('question',None)
    out.pop('confirmed_at',None)
    out.pop('confirmed_reply',None)
    out['user_at']=at
    if prior and at and confirmed(q):
        out['confirmed_at']=at
        out['confirmed_reply']=prior.get('reply','')
        out['ask']=prior.get('ask') or q
    else:
        out.setdefault('ask',q)
    out['last']=q


def assistant(out, message, clean):
    out['reply']=clean(message)
    out['question']=clean(question(message),160)
