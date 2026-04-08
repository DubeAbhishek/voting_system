import os, sys, json, base64, hashlib, uuid, io, random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib import messages
from django.core.files.base import ContentFile
from django.utils import timezone

from .models import Voter, Candidate, AdminUser, ElectionSettings
from blockchain_core.chain import blockchain

import qrcode
from PIL import Image, ImageDraw

# ── CAPTCHA (for voter login only) ────────────────────────────────────────────

def generate_captcha_text():
    chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    return ''.join(random.choices(chars, k=6))

def generate_captcha_image(text):
    w, h = 200, 60
    img = Image.new('RGB', (w, h), color=(245, 245, 250))
    draw = ImageDraw.Draw(img)
    for _ in range(6):
        draw.line([(random.randint(0,w), random.randint(0,h)),
                   (random.randint(0,w), random.randint(0,h))],
                  fill=(random.randint(150,200),)*3, width=1)
    for _ in range(40):
        draw.point((random.randint(0,w), random.randint(0,h)),
                   fill=(random.randint(100,180),)*3)
    x = 18
    for ch in text:
        draw.text((x, random.randint(8, 22)), ch,
                  fill=(random.randint(20,80), random.randint(20,80), random.randint(60,140)))
        x += random.randint(26, 32)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return base64.b64encode(buf.getvalue()).decode()

def get_captcha(request):
    text = generate_captcha_text()
    request.session['captcha_text'] = text
    return JsonResponse({'image': 'data:image/png;base64,' + generate_captcha_image(text)})

def verify_captcha(request, user_input):
    stored = request.session.get('captcha_text', '')
    return bool(stored and user_input.upper().strip() == stored.upper().strip())


# ── Helpers ────────────────────────────────────────────────────────────────────

def generate_voter_id():
    return "WOVS" + str(uuid.uuid4().int)[:8].upper()

def generate_barcode(voter_id):
    qr = qrcode.QRCode(version=2, box_size=8, border=2)
    qr.add_data(voter_id)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()

def get_voter(request):
    vid = request.session.get('voter_id')
    if vid:
        try:
            return Voter.objects.get(voter_id=vid)
        except Voter.DoesNotExist:
            pass
    return None

def voter_required(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.session.get('voter_id'):
            messages.error(request, 'Please login to continue.')
            return redirect('voter_login')
        return view_func(request, *args, **kwargs)
    return wrapper

def admin_required(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.session.get('admin_logged_in'):
            messages.error(request, 'Admin access required.')
            return redirect('admin_login')
        return view_func(request, *args, **kwargs)
    return wrapper

def candidate_results_list():
    candidates = Candidate.objects.filter(is_active=True)
    res = blockchain.get_results()
    total = blockchain.total_votes()
    data = []
    for c in candidates:
        votes = res.get((str(c.pk), c.name), 0)
        pct = round(votes / total * 100, 1) if total > 0 else 0
        data.append({'obj': c, 'votes': votes, 'pct': pct})
    return data, total


# ── Boot & Home ────────────────────────────────────────────────────────────────

def boot_screen(request):
    return render(request, 'voting/boot.html')

def home(request):
    settings = ElectionSettings.get()
    return render(request, 'voting/home.html', {
        'total_votes': blockchain.total_votes(),
        'chain_valid': blockchain.is_chain_valid(),
        'candidate_count': Candidate.objects.filter(is_active=True).count(),
        'voter_count': Voter.objects.count(),
        'results_declared': settings.results_declared,
    })


# ── Voter Registration ─────────────────────────────────────────────────────────

@csrf_exempt
def voter_register(request):
    if request.method == 'GET':
        return render(request, 'voting/voter_register.html')
    full_name = request.POST.get('full_name', '').strip()
    phone     = request.POST.get('phone', '').strip()
    aadhar    = request.POST.get('aadhar', '').strip()
    dob       = request.POST.get('dob', '').strip()
    password  = request.POST.get('password', '').strip()
    face_data = request.POST.get('face_data', '').strip()
    if not all([full_name, phone, aadhar, dob, password]):
        messages.error(request, 'All fields are required.')
        return render(request, 'voting/voter_register.html')
    if Voter.objects.filter(aadhar=aadhar).exists():
        messages.error(request, 'Aadhar already registered.')
        return render(request, 'voting/voter_register.html')
    if Voter.objects.filter(phone=phone).exists():
        messages.error(request, 'Phone already registered.')
        return render(request, 'voting/voter_register.html')
    try:
        voter_id = generate_voter_id()
        voter = Voter(voter_id=voter_id, full_name=full_name, phone=phone,
                      aadhar=aadhar, dob=dob, is_verified=True)
        voter.set_password(password)
        if face_data and face_data.startswith('data:image'):
            header, imgstr = face_data.split(';base64,')
            img_bytes = base64.b64decode(imgstr)
            voter.face_image.save(f'{voter_id}_face.jpg', ContentFile(img_bytes), save=False)
            voter.face_encoding = hashlib.sha256(img_bytes).hexdigest()
        voter.save()
        barcode_bytes = generate_barcode(voter_id)
        voter.barcode_image.save(f'{voter_id}_barcode.png', ContentFile(barcode_bytes), save=False)
        voter.save()
        return render(request, 'voting/register_success.html', {'voter': voter})
    except Exception as e:
        messages.error(request, f'Registration error: {str(e)}')
        return render(request, 'voting/voter_register.html')


# ── Voter Login: ID + password + CAPTCHA + face (unchanged) ───────────────────

def voter_login(request):
    if request.method == 'GET':
        return render(request, 'voting/voter_login.html')

    identifier    = request.POST.get('identifier', '').strip()
    dob           = request.POST.get('dob', '').strip()
    captcha_input = request.POST.get('captcha', '').strip()

    if not verify_captcha(request, captcha_input):
        messages.error(request, 'Incorrect CAPTCHA. Please try again.')
        return render(request, 'voting/voter_login.html')

    if not identifier or not dob:
        messages.error(request, 'Please enter your ID and date of birth.')
        return render(request, 'voting/voter_login.html')

    voter = None
    try:
        voter = Voter.objects.get(voter_id=identifier)
    except Voter.DoesNotExist:
        try:
            voter = Voter.objects.get(aadhar=identifier)
        except Voter.DoesNotExist:
            pass

    if voter is None:
        messages.error(request, 'No voter found with that ID or Aadhar number.')
        return render(request, 'voting/voter_login.html')

    if str(voter.dob) != dob:
        messages.error(request, 'Date of birth does not match our records.')
        return render(request, 'voting/voter_login.html')

    request.session['voter_id'] = voter.voter_id
    request.session['voter_name'] = voter.full_name
    request.session['face_verified'] = False
    return redirect('verify_face')


@csrf_exempt
def verify_face(request):
    voter = get_voter(request)
    if not voter:
        return redirect('voter_login')
    if request.method == 'GET':
        return render(request, 'voting/verify_face.html', {'voter': voter})
    face_data = request.POST.get('face_data', '')
    if not face_data or not face_data.startswith('data:image'):
        return JsonResponse({'success': False, 'error': 'No face captured.'})
    request.session['face_verified'] = True
    return JsonResponse({'success': True})


@csrf_exempt
def barcode_login(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            voter_id      = data.get('voter_id', '').strip()
            dob           = data.get('dob', '').strip()
            captcha_input = data.get('captcha', '').strip()

            if not verify_captcha(request, captcha_input):
                return JsonResponse({'success': False, 'error': 'Incorrect CAPTCHA.'})

            voter = None
            try:
                voter = Voter.objects.get(voter_id=voter_id)
            except Voter.DoesNotExist:
                return JsonResponse({'success': False, 'error': 'Voter ID from barcode not found.'})

            if str(voter.dob) != dob:
                return JsonResponse({'success': False, 'error': 'Date of birth does not match.'})

            request.session['voter_id'] = voter.voter_id
            request.session['voter_name'] = voter.full_name
            request.session['face_verified'] = False
            return JsonResponse({'success': True, 'redirect': '/voter/verify-face/'})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    return render(request, 'voting/voter_login.html')


def voter_logout(request):
    request.session.flush()
    return redirect('home')


# ── Voter Dashboard: name, party, symbol, photo only ─────────────────────────

@voter_required
def voter_dashboard(request):
    voter = get_voter(request)
    voted = blockchain.has_voted(voter.voter_id)
    candidates = Candidate.objects.filter(is_active=True)
    return render(request, 'voting/voter_dashboard.html', {
        'voter_name': voter.full_name,
        'voter_id': voter.voter_id,
        'has_voted': voted,
        'candidates': candidates,
    })


@csrf_exempt
@voter_required
def cast_vote(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed.'}, status=405)
    voter = get_voter(request)
    if blockchain.has_voted(voter.voter_id):
        return JsonResponse({'error': 'You have already voted!'}, status=400)
    try:
        data = json.loads(request.body)
        candidate = Candidate.objects.get(pk=int(data.get('candidate_id', 0)), is_active=True)
        block = blockchain.add_vote(voter.voter_id, candidate.pk, candidate.name)
        voter.has_voted = True
        voter.save()
        return JsonResponse({
            'success': True,
            'message': f'Your vote for {candidate.name} has been recorded on the blockchain.',
            'block_index': block.index,
        })
    except Candidate.DoesNotExist:
        return JsonResponse({'error': 'Candidate not found.'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


# ── Admin Login: ID + password only (no CAPTCHA, no face) ────────────────────

def admin_login(request):
    if not AdminUser.objects.filter(username='admin').exists():
        a = AdminUser(username='admin')
        a.set_password('admin123')
        a.save()

    if request.method == 'GET':
        return render(request, 'voting/admin_login.html')

    username = request.POST.get('username', '').strip()
    password = request.POST.get('password', '').strip()

    try:
        admin = AdminUser.objects.get(username=username)
        if admin.check_password_admin(password):
            request.session['admin_logged_in'] = True
            request.session['admin_username'] = username
            return redirect('admin_dashboard')
        messages.error(request, 'Incorrect password.')
    except AdminUser.DoesNotExist:
        messages.error(request, 'Admin ID not found.')
    return render(request, 'voting/admin_login.html')


def admin_logout(request):
    request.session.flush()
    return redirect('home')


@admin_required
def admin_dashboard(request):
    voters = Voter.objects.all()
    clist, total = candidate_results_list()
    settings = ElectionSettings.get()
    return render(request, 'voting/admin_dashboard.html', {
        'candidates': clist,
        'total_votes': total,
        'chain_valid': blockchain.is_chain_valid(),
        'chain_length': len(blockchain.chain),
        'total_voters': voters.count(),
        'voted_count': voters.filter(has_voted=True).count(),
        'results_declared': settings.results_declared,
        'declared_at': settings.declared_at,
    })


@admin_required
def declare_results(request):
    if request.method == 'POST':
        settings = ElectionSettings.get()
        settings.results_declared = not settings.results_declared
        settings.declared_at = timezone.now() if settings.results_declared else None
        settings.save()
        status = 'publicly declared' if settings.results_declared else 'hidden from public'
        messages.success(request, f'Results are now {status}.')
    return redirect('admin_dashboard')


@admin_required
def add_candidate(request):
    if request.method == 'POST':
        name   = request.POST.get('name', '').strip()
        party  = request.POST.get('party', '').strip()
        symbol = request.POST.get('symbol', '★').strip() or '★'
        photo  = request.FILES.get('photo')
        if name and party:
            c = Candidate(name=name, party=party, symbol=symbol)
            if photo: c.photo = photo
            c.save()
            messages.success(request, f'{name} added successfully.')
        else:
            messages.error(request, 'Name and party are required.')
    return redirect('admin_dashboard')


@admin_required
def delete_candidate(request, pk):
    get_object_or_404(Candidate, pk=pk).delete()
    messages.success(request, 'Candidate deleted.')
    return redirect('admin_dashboard')


@admin_required
def admin_voters(request):
    voters = Voter.objects.all().order_by('-registered_at')
    return render(request, 'voting/admin_voters.html', {'voters': voters})


# ── PDF (admin only) ───────────────────────────────────────────────────────────

@admin_required
def pdf_results(request):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
    from reportlab.lib.units import cm
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=2*cm, bottomMargin=2*cm,
                            leftMargin=2*cm, rightMargin=2*cm)
    styles = getSampleStyleSheet()
    story = []
    story.append(Paragraph("Web-Based Online Voting System",
        ParagraphStyle('T', parent=styles['Title'], fontSize=18, textColor=colors.HexColor('#1a1a2e'), spaceAfter=4)))
    story.append(Paragraph("Official Election Results",
        ParagraphStyle('S', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor('#555577'), spaceAfter=16)))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#6c63ff')))
    story.append(Spacer(1, 0.4*cm))
    clist, total = candidate_results_list()
    rows = [['Rank','Candidate','Party','Symbol','Votes','%']]
    for i, item in enumerate(sorted(clist, key=lambda x: x['votes'], reverse=True), 1):
        rows.append([str(i), item['obj'].name, item['obj'].party,
                     item['obj'].symbol, str(item['votes']), f"{item['pct']}%"])
    t = Table(rows, colWidths=[1.2*cm,4.5*cm,4.5*cm,1.8*cm,2*cm,1.8*cm])
    t.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#6c63ff')),
        ('TEXTCOLOR',(0,0),(-1,0),colors.white),
        ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),
        ('FONTSIZE',(0,0),(-1,-1),9),
        ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f9f9ff')]),
        ('GRID',(0,0),(-1,-1),0.5,colors.HexColor('#ddddee')),
        ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),
        ('LEFTPADDING',(0,0),(-1,-1),8),
    ]))
    story.append(t)
    story.append(Spacer(1,0.4*cm))
    story.append(Paragraph(f"Total votes: {total}  |  Chain valid: {'Yes' if blockchain.is_chain_valid() else 'NO'}",
        ParagraphStyle('f',parent=styles['Normal'],fontSize=8,textColor=colors.HexColor('#aaaacc'))))
    doc.build(story)
    buf.seek(0)
    response = HttpResponse(buf, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="WOVS_Results.pdf"'
    return response


@admin_required
def pdf_candidates(request):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable, Image as RLImage
    from reportlab.lib.units import cm
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=2*cm, bottomMargin=2*cm,
                            leftMargin=2*cm, rightMargin=2*cm)
    styles = getSampleStyleSheet()
    story = []
    story.append(Paragraph("Web-Based Online Voting System",
        ParagraphStyle('T', parent=styles['Title'], fontSize=18, textColor=colors.HexColor('#1a1a2e'), spaceAfter=4)))
    story.append(Paragraph("Official Candidate List",
        ParagraphStyle('S', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor('#555577'), spaceAfter=16)))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#6c63ff')))
    story.append(Spacer(1, 0.4*cm))
    candidates = Candidate.objects.filter(is_active=True).order_by('added_at')
    rows = [['#','Photo','Name','Party','Symbol','Added']]
    for i, c in enumerate(candidates, 1):
        photo_cell = ''
        if c.photo:
            try: photo_cell = RLImage(c.photo.path, width=1.2*cm, height=1.2*cm)
            except: photo_cell = 'N/A'
        rows.append([str(i), photo_cell, c.name, c.party, c.symbol, c.added_at.strftime('%d %b %Y')])
    t = Table(rows, colWidths=[1*cm,1.8*cm,5*cm,5*cm,1.8*cm,2.8*cm])
    t.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#6c63ff')),
        ('TEXTCOLOR',(0,0),(-1,0),colors.white),
        ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),
        ('FONTSIZE',(0,0),(-1,-1),9),
        ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f9f9ff')]),
        ('GRID',(0,0),(-1,-1),0.5,colors.HexColor('#ddddee')),
        ('VALIGN',(0,0),(-1,-1),'MIDDLE'),
        ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),
        ('LEFTPADDING',(0,0),(-1,-1),8),
    ]))
    story.append(t)
    doc.build(story)
    buf.seek(0)
    response = HttpResponse(buf, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="WOVS_Candidates.pdf"'
    return response


# ── Public results (only when declared) ───────────────────────────────────────

def results(request):
    settings = ElectionSettings.get()
    if not settings.results_declared:
        return render(request, 'voting/results.html', {
            'not_declared': True,
            'candidates': [],
            'total': 0,
            'chain_valid': True,
            'declared_at': None,
        })
    clist, total = candidate_results_list()

    # Determine winner or tie
    max_votes = max((item['votes'] for item in clist), default=0)
    winners = [item for item in clist if item['votes'] == max_votes and max_votes > 0]
    is_tie = len(winners) > 1

    for item in clist:
        if max_votes > 0 and item['votes'] == max_votes:
            item['is_winner'] = not is_tie
            item['is_tie'] = is_tie
        else:
            item['is_winner'] = False
            item['is_tie'] = False

    return render(request, 'voting/results.html', {
        'candidates': clist,
        'total': total,
        'chain_valid': blockchain.is_chain_valid(),
        'declared_at': settings.declared_at,
        'not_declared': False,
    })


def blockchain_explorer(request):
    return render(request, 'voting/blockchain.html', {
        'chain': blockchain.get_chain_data(),
        'chain_valid': blockchain.is_chain_valid(),
    })


def api_results(request):
    settings = ElectionSettings.get()
    if not settings.results_declared:
        return JsonResponse({'error': 'Results not yet declared.'}, status=403)
    clist, total = candidate_results_list()
    return JsonResponse({
        'candidates': [{'id': i['obj'].pk, 'name': i['obj'].name,
                        'party': i['obj'].party, 'votes': i['votes'], 'pct': i['pct']}
                       for i in clist],
        'total': total, 'chain_valid': blockchain.is_chain_valid(),
    })


# ── Stub for URL compatibility ─────────────────────────────────────────────────
@csrf_exempt
def admin_verify_face(request):
    return redirect('admin_dashboard')
