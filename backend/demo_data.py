from datetime import datetime
from itertools import count
from math import isfinite
from threading import RLock

from werkzeug.security import check_password_hash, generate_password_hash


class DemoError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


ROLES = {1: 'Admin', 2: 'Teacher', 3: 'Student'}
ID_FIELDS = {'users': 'UserID', 'questions': 'QuestionID', 'exampapers': 'PaperID', 'examrecords': 'RecordID'}
COLUMNS = {
    'users': {'Username': 'Username', 'RealName': 'Name', 'Email': 'Email', 'RoleName': 'Role'},
    'questions': {'QuestionText': 'Question', 'Subject': 'Subject', 'CreatorName': 'Author', 'QuestionType': 'Type', 'Difficulty': 'Difficulty'},
    'exampapers': {'PaperName': 'Exam', 'Subject': 'Subject', 'CreatorName': 'Author', 'TotalScore': 'Total points', 'Duration': 'Time limit (min)'},
    'examrecords': {'RealName': 'Name', 'PaperName': 'Exam', 'Score': 'Score'},
}
SEARCH_FIELDS = {
    'users': ('Username', 'RealName'),
    'questions': ('QuestionText', 'Subject'),
    'exampapers': ('PaperName', 'Subject'),
    'examrecords': ('RealName', 'PaperName'),
}
lock = RLock()

_users = {
    uid: {'UserID': uid, 'Username': username, 'RealName': name, 'Email': '', 'RoleID': uid, 'IsActive': 1,
          'Password': generate_password_hash(password)}
    for uid, username, name, password in (
        (1, 'admin', 'Demo Administrator', 'Admin123'),
        (2, 'teacher', 'Demo Teacher', 'Teacher123'),
        (3, 'student', 'Demo Student', 'Student123'),
    )
}
_questions = {
    qid: {'QuestionID': qid, 'Subject': 'Database Fundamentals', 'CreatedBy': 2,
          'QuestionText': text, 'QuestionType': kind, 'Difficulty': difficulty, 'CorrectAnswer': answer,
          **{f'Option{letter}': value for letter, value in zip('ABCD', options)}}
    for qid, text, kind, difficulty, answer, options in (
        (1, 'Which SQL keyword retrieves data?', 1, 1, 'A', ('SELECT', 'UPDATE', 'INSERT', 'DELETE')),
        (2, 'Which constraints can enforce uniqueness in a column?', 2, 2, 'AC', ('PRIMARY KEY', 'DEFAULT', 'UNIQUE', 'NOT NULL')),
        (3, 'A foreign key can enforce referential integrity between tables.', 3, 2, 'A', ('True', 'False', '', '')),
    )
}
_papers = {
    pid: {'PaperID': pid, 'PaperName': name, 'Subject': 'Database Fundamentals', 'Duration': 20,
          'TotalScore': 100, 'IsPublished': published, 'IsActive': 1, 'CreatedBy': 2}
    for pid, name, published in ((1, 'Database Fundamentals Practice Exam', 1), (2, 'Database Fundamentals Draft', 0))
}
_records = {1: {'RecordID': 1, 'UserID': 3, 'PaperID': 1, 'Score': 70, 'IsSubmitted': 1}}
_links = {1: {1: 30.0, 2: 40.0, 3: 30.0}, 2: {}}
_tables = {'users': _users, 'questions': _questions, 'exampapers': _papers, 'examrecords': _records}
_ids = {category: count(max(table, default=0) + 1) for category, table in _tables.items()}
_conflicts = {
    lid: {'LogID': lid, 'TableName': 'Questions', 'RecordID': lid, 'OperationType': 'INSERT', 'TargetDB': target,
          'SourceDB': 'mysql', 'ChangeTime': datetime.now().isoformat(sep=' ', timespec='minutes'),
          'ChangeData': {'QuestionID': lid, 'QuestionText': _questions[lid]['QuestionText']},
          'ErrorMessage': 'Simulated conflict: the primary key already exists in the target database.', 'IsSynced': 2}
    for lid, target in ((1, 'postgres'), (2, 'SQLServer'), (3, 'postgres'))
}


def _text(data, field):
    value = data.get(field)
    return value.strip() if isinstance(value, str) else ''


def _required(data, field, label, limit=None):
    text = _text(data, field)
    if not text:
        raise DemoError(f'Enter {label}.')
    if limit is not None and len(text) > limit:
        raise DemoError(f'{label.capitalize()} must be {limit} characters or fewer.')
    return text


def _integer(value, label, minimum=1, maximum=None):
    if isinstance(value, str) and value.isdecimal():
        value = int(value)
    if type(value) is not int or value < minimum or maximum is not None and value > maximum:
        raise DemoError(f'Invalid {label}.')
    return value


def _points(value, minimum=0):
    try:
        if isinstance(value, bool):
            raise ValueError
        result = float(value)
    except (TypeError, ValueError):
        raise DemoError('Enter a valid number of points.') from None
    if not isfinite(result) or result < minimum:
        raise DemoError(f'Points must be at least {minimum}.')
    return round(result, 2)


def _get(category, key):
    row = _tables[category].get(_integer(key, 'record ID'))
    if row is None:
        raise DemoError('Record not found.', 404)
    return row


def _category(data):
    value = data.get('category')
    if not isinstance(value, str) or value not in _tables:
        raise DemoError('Unknown data category.')
    return value


def _public_user(user):
    return {**{key: value for key, value in user.items() if key != 'Password'}, 'RoleName': ROLES[user['RoleID']]}


def login(username, password):
    with lock:
        user = next((u for u in _users.values() if u['Username'].casefold() == username.casefold()), None)
        if user is None or not check_password_hash(user['Password'], password):
            return None
        return _public_user(user)


def active_user(user_id, username):
    with lock:
        user = _users.get(user_id)
        if user and user['IsActive'] and user['Username'] == username:
            return _public_user(user)
        return None


def _staff(actor):
    if actor['role'] not in ('Admin', 'Teacher'):
        raise DemoError('Only staff can perform this action.', 403)


def _owns(row, actor):
    _staff(actor)
    if actor['role'] != 'Admin' and row['CreatedBy'] != actor['user_id']:
        raise DemoError('Teachers can only make changes to their own records.', 403)


def _person_name(user_id):
    user = _users.get(user_id)
    return user['RealName'] if user else 'Former user'


def _paper_questions(paper, *, include_answers=False):
    paper_id = paper['PaperID']
    rows = []
    for position, (qid, points) in enumerate(_links[paper_id].items(), 1):
        question = _questions[qid]
        row = {**question, 'PaperID': paper_id, 'QuestionOrder': position, 'AssignedScore': points}
        if not include_answers:
            row.pop('CorrectAnswer', None)
        rows.append(row)
    return rows


def query(category, keyword, user_id, is_admin, *, is_student=False):
    if category == 'users':
        rows = [_public_user(row) for row in _users.values()
                if is_admin or row['UserID'] == user_id]
    elif category == 'questions':
        rows = [{**row, 'CreatorName': _person_name(row['CreatedBy'])} for row in _questions.values()]
    elif category == 'exampapers':
        rows = [{**row, 'CreatorName': _person_name(row['CreatedBy']), 'questions': _paper_questions(row)}
                for row in _papers.values()]
    else:
        rows = [{**row, 'RealName': _person_name(row['UserID']), 'PaperName': _papers[row['PaperID']]['PaperName']}
                for row in _records.values() if not is_student or row['UserID'] == user_id]
    keyword = keyword.casefold()
    return {
        'status': 'success',
        'list': [row for row in rows if any(keyword in str(row.get(field, '')).casefold()
                                            for field in SEARCH_FIELDS[category])],
        'columns': [{'prop': field, 'label': label} for field, label in COLUMNS[category].items()],
    }


def _account_fields(form, current, *, admin, student_registration=False):
    data = {**current, **form}
    username = _required(data, 'Username', 'a username', 32)
    if len(username) < 3 or not all(ch.isascii() and (ch.isalnum() or ch in '_.-') for ch in username):
        raise DemoError('Use 3–32 letters, digits, underscores, dots, or hyphens for the username.')
    if any(user['Username'].casefold() == username.casefold() and user['UserID'] != current.get('UserID')
           for user in _users.values()):
        raise DemoError('This username is already in use.', 409)
    role = 3 if student_registration else (
        _integer(data.get('RoleID', 3), 'role', 1, 3) if admin else current['RoleID']
    )
    active = _integer(data.get('IsActive', 1), 'account state', 0, 1) if admin else current.get('IsActive', 1)
    if current.get('UserID') == 1 and (role != 1 or not active):
        raise DemoError('The primary demo administrator must stay active.')
    if role != 3 and any(r['UserID'] == current.get('UserID') for r in _records.values()):
        raise DemoError('Remove existing student scores before changing this role.', 409)
    password = form.get('Password')
    if password or not current:
        if not isinstance(password, str) or not 8 <= len(password) <= 128 or not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
            raise DemoError('Use a password of 8–128 characters with both letters and digits.')
        password_hash = generate_password_hash(password)
    else:
        password_hash = current['Password']
    return {'Username': username, 'RealName': _required(data, 'RealName', 'a full name', 100),
            'Email': _text(data, 'Email'), 'RoleID': role, 'IsActive': active, 'Password': password_hash}


def register(data):
    form = {'Username': data.get('username'), 'RealName': data.get('real_name'),
            'Email': data.get('email'), 'Password': data.get('password')}
    user = {'UserID': next(_ids['users']), **_account_fields(form, {}, admin=False, student_registration=True)}
    _users[user['UserID']] = user
    return _public_user(user)


def _author(form, actor, current):
    if actor['role'] == 'Admin':
        creator = _get('users', form.get('CreatedBy') or current.get('CreatedBy') or actor['user_id'])
        if creator['RoleID'] not in (1, 2):
            raise DemoError('Choose a teacher or administrator as the author.')
        return creator['UserID']
    return actor['user_id']


def _question_fields(form, actor, current):
    data = {**current, **form}
    kind = _integer(data.get('QuestionType'), 'question type', 1, 3)
    options = {f'Option{letter}': _text(data, f'Option{letter}') for letter in 'ABCD'}
    if kind == 3:
        options.update(OptionA='True', OptionB='False', OptionC='', OptionD='')
    available = {key[-1] for key, value in options.items() if value}
    if len(available) < 2:
        raise DemoError('Enter at least two answer options.')
    answer = ''.join(_text(data, 'CorrectAnswer').upper().split())
    if not answer or set(answer) - available or len(set(answer)) != len(answer):
        raise DemoError('Enter the letters of the correct options, such as A or AC.')
    if kind != 2 and len(answer) != 1:
        raise DemoError('Choose exactly one correct option for this question type.')
    subject = _required(data, 'Subject', 'a subject', 100)
    if any(current.get('QuestionID') in questions and _papers[pid]['Subject'].casefold() != subject.casefold()
           for pid, questions in _links.items()):
        raise DemoError('Remove this question from exams with a different subject first.', 409)
    return {'QuestionText': _required(data, 'QuestionText', 'the question text'), 'Subject': subject,
            'QuestionType': kind, 'Difficulty': _integer(data.get('Difficulty'), 'difficulty', 1, 5),
            'CorrectAnswer': ''.join(sorted(answer)), 'CreatedBy': _author(form, actor, current), **options}


def _paper_fields(form, actor, current):
    data = {**current, **form}
    subject = _required(data, 'Subject', 'a subject', 100)
    points = _points(data.get('TotalScore'), minimum=1)
    links = _links.get(current.get('PaperID'), {})
    published = _integer(data.get('IsPublished', 0), 'publication state', 0, 1)
    if any(_questions[qid]['Subject'].casefold() != subject.casefold() for qid in links):
        raise DemoError('All linked questions must have the same subject as the exam.')
    if sum(links.values()) > points or any(r['PaperID'] == current.get('PaperID') and r['Score'] > points for r in _records.values()):
        raise DemoError('Total points cannot be lower than the assigned points or recorded scores.')
    if published and not links:
        raise DemoError('Add at least one question before publishing an exam.')
    return {'PaperName': _required(data, 'PaperName', 'an exam title', 120), 'Subject': subject,
            'TotalScore': points, 'Duration': _integer(data.get('Duration'), 'time limit', 1, 600),
            'IsPublished': published, 'IsActive': 1, 'CreatedBy': _author(form, actor, current)}


def _record_fields(form, current):
    data = {**current, **form}
    student = _get('users', data.get('UserID'))
    paper = _get('exampapers', data.get('PaperID'))
    score = _points(data.get('Score'))
    if student['RoleID'] != 3 or score > paper['TotalScore']:
        raise DemoError('Select a student and enter a score within the exam total.')
    if any(row['RecordID'] != current.get('RecordID') and row['UserID'] == student['UserID'] and row['PaperID'] == paper['PaperID']
           for row in _records.values()):
        raise DemoError('A score already exists for this student and exam.', 409)
    return {'UserID': student['UserID'], 'PaperID': paper['PaperID'], 'Score': score, 'IsSubmitted': 1}


def write_record(actor, request, *, editing=False):
    category = _category(request)
    form = request.get('data')
    if not isinstance(form, dict):
        raise DemoError('Expected a record to save.')
    id_field = ID_FIELDS[category]
    current = _get(category, form.get(id_field)) if editing else {}
    if category == 'users':
        admin = actor['role'] == 'Admin'
        if not admin and (not editing or current['UserID'] != actor['user_id']):
            raise DemoError('Only administrators can manage other user accounts.', 403)
        values = _account_fields(form, current, admin=admin)
    else:
        _staff(actor)
        if editing and category in ('questions', 'exampapers'):
            _owns(current, actor)
        if category == 'questions':
            values = _question_fields(form, actor, current)
        elif category == 'exampapers':
            values = _paper_fields(form, actor, current)
        else:
            values = _record_fields(form, current)
    record_id = current[id_field] if editing else next(_ids[category])
    _tables[category][record_id] = {id_field: record_id, **values}
    if category == 'exampapers' and not editing:
        _links[record_id] = {}
    return {'status': 'success', 'id': record_id, 'message': 'Record saved.'}


def delete_record(actor, request):
    category = _category(request)
    _staff(actor)
    row = _get(category, request.get('id'))
    key = row[ID_FIELDS[category]]
    if category == 'users':
        if actor['role'] != 'Admin':
            raise DemoError('Only administrators can delete user accounts.', 403)
        if key in (1, actor['user_id']):
            raise DemoError('You cannot delete the primary administrator or your own account.')
        if any(record['UserID'] == key for record in _records.values()):
            raise DemoError('Delete this user’s score records first.', 409)
        if any(item['CreatedBy'] == key for item in [*_questions.values(), *_papers.values()]):
            raise DemoError('Reassign or delete this user’s questions and exams first.', 409)
    elif category == 'questions':
        _owns(row, actor)
        if any(key in links for links in _links.values()):
            raise DemoError('Remove this question from its exams before deleting it.', 409)
    elif category == 'exampapers':
        _owns(row, actor)
        if any(record['PaperID'] == key for record in _records.values()):
            raise DemoError('Delete this exam’s score records first.', 409)
        _links.pop(key)
    del _tables[category][key]
    return {'status': 'success', 'message': 'Record deleted.'}


def options(actor):
    _staff(actor)
    return {'students': [_public_user(user) for user in _users.values() if user['RoleID'] == 3 and user['IsActive']],
            'papers': list(_papers.values()),
            'teachers': [_public_user(user) for user in _users.values() if user['RoleID'] in (1, 2) and user['IsActive']]}


def change_links(actor, data, action):
    paper = _get('exampapers', data.get('paper_id'))
    _owns(paper, actor)
    links = _links[paper['PaperID']]
    if action == 'link':
        ids = data.get('question_ids')
        if not isinstance(ids, list) or not ids:
            raise DemoError('Select at least one question.')
        questions = [_get('questions', qid) for qid in ids]
        if any(q['Subject'].casefold() != paper['Subject'].casefold() for q in questions):
            raise DemoError('The questions must have the same subject as the exam.')
        new_ids = dict.fromkeys(q['QuestionID'] for q in questions if q['QuestionID'] not in links)
        if sum(links.values()) + 2 * len(new_ids) > paper['TotalScore']:
            raise DemoError('The new questions would exceed the exam total.')
        links.update(dict.fromkeys(new_ids, 2.0))
    else:
        qid = _integer(data.get('question_id'), 'question ID')
        if qid not in links:
            raise DemoError('This question is not linked to the exam.', 404)
        if action == 'remove':
            if paper['IsPublished'] and len(links) == 1:
                raise DemoError('Unpublish the exam before removing its last question.')
            del links[qid]
        else:
            points = _points(data.get('assigned_score'), minimum=0.01)
            if sum(points if key == qid else value for key, value in links.items()) > paper['TotalScore'] + 1e-9:
                raise DemoError('Assigned points would exceed the exam total.')
            links[qid] = points
    return {'status': 'success', 'message': 'Exam updated.'}


def student_papers(actor):
    if actor['role'] != 'Student':
        raise DemoError('Only students can open an exam.', 403)
    return {'status': 'success', 'papers': [paper for paper in _papers.values() if paper['IsPublished']]}


def student_exam(actor, paper_id):
    if actor['role'] != 'Student':
        raise DemoError('Only students can open an exam.', 403)
    paper = _get('exampapers', paper_id)
    if not paper['IsPublished']:
        raise DemoError('This exam is not published.', 403)
    return {'status': 'success', 'paper': paper, 'questions': _paper_questions(paper)}


def submit_exam(actor, data, score_exam):
    paper = student_exam(actor, data.get('paper_id'))['paper']
    answers = data.get('answers', {})
    if not isinstance(answers, dict):
        raise DemoError('Expected an answers object.')
    score = score_exam(paper, _paper_questions(paper, include_answers=True), answers)
    uid, pid = actor['user_id'], paper['PaperID']
    existing = next((row for row in _records.values() if row['UserID'] == uid and row['PaperID'] == pid), None)
    record_id = existing['RecordID'] if existing else next(_ids['examrecords'])
    _records[record_id] = {'RecordID': record_id, 'UserID': uid, 'PaperID': pid, 'Score': score, 'IsSubmitted': 1}
    return {'status': 'success', 'message': 'Exam submitted.', 'record_id': record_id, 'score': score}


def open_conflicts():
    return {'status': 'success', 'list': [row for row in _conflicts.values() if row['IsSynced'] == 2]}


def sync_stats():
    counts = [sum(row['IsSynced'] == state for row in _conflicts.values()) for state in (1, 2, 3)]
    synced, pending, ignored = counts
    succeeded = 2 + synced
    return {'total_synced': succeeded, 'total_conflicts': pending, 'total_processed': synced + ignored,
            'total_pending': 0, 'sync_success_rate': round(succeeded / (2 + len(_conflicts)) * 100, 2),
            'chart_data': [{'name': name, 'value': value} for name, value in
                           [('Successful', succeeded), ('Open', pending), ('Ignored', ignored)]]}


def resolve_conflict(actor, data):
    if actor['role'] != 'Admin':
        raise DemoError('Only administrators can resolve synchronization conflicts.', 403)
    conflict = _conflicts.get(_integer(data.get('log_id'), 'conflict ID'))
    if not conflict or _text(data, 'target_db').casefold() != conflict['TargetDB'].casefold():
        raise DemoError('Conflict not found.', 404)
    action = data.get('action')
    if action not in ('force_sync', 'ignore'):
        raise DemoError('Select a conflict action.')
    if conflict['IsSynced'] != 2:
        return {'status': 'success', 'message': 'This simulated conflict has already been processed.'}
    conflict['IsSynced'] = 1 if action == 'force_sync' else 3
    return {'status': 'success', 'message': 'Simulated change synchronized.' if action == 'force_sync' else 'Simulated conflict ignored.'}
