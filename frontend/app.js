const { createApp, ref, computed, nextTick, onMounted, onBeforeUnmount } = Vue;

// Configure the API base URL for the deployment environment.
const servedMode = document.querySelector('meta[name="exam-demo-mode"]')?.content;
const servedByFlask = servedMode === 'english' || servedMode === 'database';
const API_BASE_URL = window.__API_BASE_URL__ || (
    servedByFlask || window.location.port === '5000' ? window.location.origin : 'http://127.0.0.1:5000'
);
const api = axios.create({
    baseURL: API_BASE_URL,
    timeout: 15000
});

const FIX_MESSAGES_STORAGE_KEY = 'exam_sync_fix_messages_v1';
const MAX_FIX_MESSAGES = 200;

const loadStoredFixMessages = () => {
    if (isDemo) return [];
    try {
        const raw = localStorage.getItem(FIX_MESSAGES_STORAGE_KEY);
        if (!raw) return [];
        const parsed = JSON.parse(raw);
        return Array.isArray(parsed) ? parsed : [];
    } catch (err) {
        console.warn('Could not read the local activity log:', err);
        return [];
    }
};

const saveStoredFixMessages = list => {
    if (isDemo) return;
    try {
        localStorage.setItem(
            FIX_MESSAGES_STORAGE_KEY,
            JSON.stringify(Array.isArray(list) ? list.slice(0, MAX_FIX_MESSAGES) : [])
        );
    } catch (err) {
        console.warn('Could not save the local activity log:', err);
    }
};

const app = createApp({
    setup() {
        // 1. Reactive state
        const isLogin = ref(false);
        const tr = (chinese, english) => isDemo ? english : chinese;
        const loginLoading = ref(false);
        const submitLoading = ref(false);
        const currentUser = ref({});
        const authToken = ref('');
        const loginForm = ref({ username: '', password: '' });
        const activeTab = ref('dataCenter');

        const stats = ref({
            total_synced: 0,
            total_conflicts: 0,
            total_processed: 0,
            sync_success_rate: 100,
            chart_data: []
        });
        const conflicts = ref([]);
        const fixMessages = ref(loadStoredFixMessages());

        const dataLoading = ref(false);
        const managedDataList = ref([]);
        const dynamicColumns = ref([]);
        const dataQueryForm = ref({ category: 'users', keyword: '' });
        const dataEditVisible = ref(false);
        const editType = ref('add');
        const editForm = ref({});
        const dbStatusList = ref([]);
        let myChart = null;

        const paperList = ref([]);
        const teacherOptions = ref([]);
        const selectedRows = ref([]);
        const selectedConflicts = ref([]);
        const targetPaperId = ref('');
        const studentOptions = ref([]);
        const paperOptions = ref([]);
        const savingScoreMap = ref({});

        // Student exam session state
        const examLoading = ref(false);
        const submittingExam = ref(false);
        const studentExamPapers = ref([]);
        const activeExamPaper = ref(null);
        const examQuestions = ref([]);
        const studentAnswers = ref({});
        const lastExamResult = ref(null);
        const elapsedSeconds = ref(0);
        let examTimerId = null;

        const formatNowTime = () => {
            const now = new Date();
            const pad = n => String(n).padStart(2, '0');
            return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
        };

        const pushFixMessage = ({ type = 'success', target = '', message = '' }) => {
            const nextList = [
                {
                    id: `${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
                    time: formatNowTime(),
                    type,
                    target: String(target || tr('系统操作', 'System action')),
                    message: String(message || '')
                },
                ...fixMessages.value
            ].slice(0, MAX_FIX_MESSAGES);

            fixMessages.value = nextList;
            saveStoredFixMessages(nextList);
        };

        const clearFixMessages = () => {
            fixMessages.value = [];
            try {
                if (!isDemo) localStorage.removeItem(FIX_MESSAGES_STORAGE_KEY);
            } catch (err) {
                console.warn(tr('清除本地消息记录失败：', 'Could not clear the local activity log:'), err);
            }
            ElementPlus.ElMessage.success(tr('已清空本地消息记录', 'Activity log cleared.'));
        };

        const stopExamTimer = () => {
            if (examTimerId !== null) {
                clearInterval(examTimerId);
                examTimerId = null;
            }
        };

        const startExamTimer = () => {
            stopExamTimer();
            elapsedSeconds.value = 0;
            examTimerId = setInterval(() => {
                elapsedSeconds.value += 1;
            }, 1000);
        };

        const formattedElapsed = computed(() => {
            const mins = Math.floor(elapsedSeconds.value / 60);
            const secs = elapsedSeconds.value % 60;
            return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
        });

        const isQuestionAnswered = q => {
            const val = studentAnswers.value[String(q.QuestionID)];
            if (Number(q.QuestionType) === 2) {
                return Array.isArray(val) && val.length > 0;
            }
            return val !== undefined && val !== null && String(val).trim() !== '';
        };

        const answeredCount = computed(() =>
            examQuestions.value.filter(q => isQuestionAnswered(q)).length
        );

        const examProgressPercent = computed(() => {
            const total = examQuestions.value.length;
            if (!total) return 0;
            return Math.round((answeredCount.value / total) * 100);
        });

        const currentRole = computed(() =>
            currentUser.value.RoleName || currentUser.value.rolename || ''
        );
        const isAdmin = computed(() => ['Admin', 'admin'].includes(currentRole.value));
        const isTeacher = computed(() => ['Teacher', 'teacher'].includes(currentRole.value));
        const isStudent = computed(() => ['Student', 'student'].includes(currentRole.value));
        const selectedPaperTotalScore = computed(() => {
            const selected = paperOptions.value.find(
                p => Number(p.PaperID) === Number(editForm.value.PaperID)
            );
            const total = Number(selected?.TotalScore ?? selected?.totalscore ?? 100);
            return Number.isFinite(total) && total > 0 ? total : 100;
        });

        // 2. Axios interceptors
        api.interceptors.request.use(
            config => {
                const requestUrl = config.url || '';
                config.headers = config.headers || {};
                if (!requestUrl.includes('/api/login') && authToken.value) {
                    config.headers.Authorization = `Bearer ${authToken.value}`;
                }
                return config;
            },
            error => Promise.reject(error)
        );

        api.interceptors.response.use(
            response => response,
            error => {
                const status = error.response?.status;
                const url = error.config?.url || '';
                if (status === 401 && !url.includes('/api/login') && isLogin.value) {
                    isLogin.value = false;
                    currentUser.value = {};
                    authToken.value = '';
                    ElementPlus.ElMessage.warning(
                        error.response?.data?.message || tr('登录凭证已失效，请重新登录', 'Your session has expired. Please sign in again.')
                    );
                }
                return Promise.reject(error);
            }
        );

        // 3. Registration and student exam actions
        const isRegisterMode = ref(false);
        const registerLoading = ref(false);
        const registerForm = ref({
            username: '',
            real_name: '',
            email: '',
            password: '',
            confirmPassword: ''
        });

        const resetStudentExamState = () => {
            stopExamTimer();
            elapsedSeconds.value = 0;
            examLoading.value = false;
            submittingExam.value = false;
            studentExamPapers.value = [];
            activeExamPaper.value = null;
            examQuestions.value = [];
            studentAnswers.value = {};
            lastExamResult.value = null;
        };

        const fetchStudentExamPapers = async () => {
            examLoading.value = true;
            try {
                const res = await api.get('/api/student/papers');
                studentExamPapers.value = Array.isArray(res.data?.papers) ? res.data.papers : [];
            } catch (err) {
                studentExamPapers.value = [];
                console.error(tr('加载已发布试卷失败：', 'Could not load published exams:'), err);
                ElementPlus.ElMessage.error(
                    err.response?.data?.message || tr('加载已发布试卷失败', 'Could not load published exams.')
                );
            } finally {
                examLoading.value = false;
            }
        };

        const clearActiveExam = () => {
            stopExamTimer();
            elapsedSeconds.value = 0;
            activeExamPaper.value = null;
            examQuestions.value = [];
            studentAnswers.value = {};
        };

        const cancelExamPaper = async () => {
            if (!activeExamPaper.value) return;
            if (answeredCount.value > 0) {
                try {
                    await ElementPlus.ElMessageBox.confirm(
                        tr(`目前已完成 ${answeredCount.value} 道题，返回后已填答案将不会保留，确定要放弃作答吗？`, `You have answered ${answeredCount.value} questions. Discard your answers and return to the exam list?`),
                        tr('返回确认', 'Discard this attempt?'),
                        {
                            confirmButtonText: tr('确定返回', 'Discard attempt'),
                            cancelButtonText: tr('继续作答', 'Keep answering'),
                            type: 'warning'
                        }
                    );
                } catch (err) {
                    if (err === 'cancel' || err === 'close') return;
                }
            }
            clearActiveExam();
        };

        const startExamPaper = async paperId => {
            if (!paperId) return;
            examLoading.value = true;
            lastExamResult.value = null;
            try {
                const res = await api.get(`/api/student/exam/${paperId}`);
                const qs = Array.isArray(res.data?.questions) ? res.data.questions : [];
                const initAnswers = {};
                qs.forEach(q => {
                    initAnswers[String(q.QuestionID)] = Number(q.QuestionType) === 2 ? [] : '';
                });
                activeExamPaper.value = res.data?.paper || null;
                examQuestions.value = qs;
                studentAnswers.value = initAnswers;
                startExamTimer();
            } catch (err) {
                console.error(tr('加载试卷题目失败：', 'Could not load the exam questions:'), err);
                ElementPlus.ElMessage.error(
                    err.response?.data?.message || tr('加载试卷题目失败', 'Could not load this exam.')
                );
            } finally {
                examLoading.value = false;
            }
        };

        const submitStudentExam = async () => {
            if (!activeExamPaper.value?.PaperID) return;

            const unanswered = examQuestions.value.length - answeredCount.value;
            if (unanswered > 0) {
                try {
                    await ElementPlus.ElMessageBox.confirm(
                        tr(`还有 ${unanswered} 道题目尚未作答，确定现在提交试卷并算分吗？`, `Unanswered questions: ${unanswered}. Submit the exam now?`),
                        tr('未答提醒', 'Unanswered questions'),
                        {
                            confirmButtonText: tr('确认交卷', 'Submit exam'),
                            cancelButtonText: tr('返回检查', 'Review answers'),
                            type: 'warning'
                        }
                    );
                } catch (err) {
                    if (err === 'cancel' || err === 'close') return;
                }
            }

            submittingExam.value = true;
            try {
                const paperSnapshot = activeExamPaper.value;
                const res = await api.post('/api/student/exam/submit', {
                    paper_id: Number(paperSnapshot.PaperID),
                    answers: studentAnswers.value
                });
                const score = res.data?.score ?? 0;
                ElementPlus.ElMessage.success(tr(`交卷成功！本次得分：${score} 分`, `Practice score: ${score} points.`));
                lastExamResult.value = {
                    paperName: paperSnapshot.PaperName,
                    score
                };
                clearActiveExam();
            } catch (err) {
                console.error(tr('交卷失败：', 'Could not submit the exam:'), err);
                ElementPlus.ElMessage.error(
                    err.response?.data?.message || tr('交卷失败', 'Could not submit the exam.')
                );
            } finally {
                submittingExam.value = false;
            }
        };

        const goToScoreReport = async () => {
            activeTab.value = 'dataCenter';
            dataQueryForm.value.category = 'examrecords';
            await nextTick();
            await executeDataQuery();
        };

        const switchAuthMode = toRegister => {
            isRegisterMode.value = Boolean(toRegister);
            if (toRegister) {
                registerForm.value = {
                    username: '',
                    real_name: '',
                    email: '',
                    password: '',
                    confirmPassword: ''
                };
            } else {
                loginForm.value.password = '';
            }
        };

        const handleRegister = async () => {
            const username = String(registerForm.value.username || '').trim();
            const real_name = String(registerForm.value.real_name || '').trim();
            const email = String(registerForm.value.email || '').trim();
            const password = String(registerForm.value.password || '');
            const confirmPassword = String(registerForm.value.confirmPassword || '');

            if (!username || !real_name || !password || !confirmPassword) {
                ElementPlus.ElMessage.warning(tr('请完整填写用户名、真实姓名、登录密码和确认密码', 'Enter a username, full name, password, and password confirmation.'));
                return;
            }
            if (!/^[a-zA-Z0-9_.-]{3,32}$/.test(username)) {
                ElementPlus.ElMessage.warning(tr('用户名须为 3-32 位字母、数字、下划线、点或短横线', 'Use 3–32 letters, digits, underscores, dots, or hyphens for your username.'));
                return;
            }
            if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
                ElementPlus.ElMessage.warning(tr('电子邮箱格式不正确，请重新输入或留空', 'Enter a valid email address or leave the field blank.'));
                return;
            }
            if (password.length < 8 || password.length > 128 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
                ElementPlus.ElMessage.warning(tr('密码需为 8-128 位且同时包含字母和数字', 'Use a password of 8–128 characters with letters and digits.'));
                return;
            }
            if (password !== confirmPassword) {
                ElementPlus.ElMessage.warning(tr('两次输入的密码不一致', 'The passwords do not match.'));
                return;
            }

            registerLoading.value = true;
            try {
                const res = await api.post('/api/register', {
                    username,
                    real_name,
                    email,
                    password
                });

                if (res.data?.status !== 'success' || !res.data?.token || !res.data?.user) {
                    throw new Error(res.data?.message || tr('注册响应数据不完整', 'The registration response was incomplete.'));
                }

                authToken.value = res.data.token;
                currentUser.value = res.data.user;
                isLogin.value = true;
                isRegisterMode.value = false;
                activeTab.value = 'dataCenter';
                dataQueryForm.value.category = 'examrecords';
                registerForm.value.password = '';
                registerForm.value.confirmPassword = '';

                ElementPlus.ElMessage.success(tr('注册成功，已自动登录', 'Account created. You are signed in.'));
                await nextTick();
                executeDataQuery();
                if (['Student', 'student'].includes(res.data.user?.RoleName || res.data.user?.rolename || '')) {
                    fetchStudentExamPapers();
                }
            } catch (err) {
                console.error(tr('注册失败：', 'Could not create the account:'), err);
                ElementPlus.ElMessage.error(
                    err.response?.data?.message || err.response?.data?.error || err.message || tr('注册失败', 'Could not create the account.')
                );
            } finally {
                registerLoading.value = false;
            }
        };

        // 4. Sign-in and sign-out
        const handleLogin = async () => {
            const username = String(loginForm.value.username || '').trim();
            const password = String(loginForm.value.password || '');

            if (!username || !password) {
                ElementPlus.ElMessage.warning(tr('请输入用户名和密码', 'Enter a username and password.'));
                return;
            }

            loginLoading.value = true;

            try {
                const res = await api.post('/api/login', { username, password });

                if (res.data?.status !== 'success' || !res.data?.token || !res.data?.user) {
                    throw new Error(res.data?.message || tr('登录响应数据不完整', 'The sign-in response was incomplete.'));
                }

                authToken.value = res.data.token;
                currentUser.value = res.data.user;
                isLogin.value = true;

                if (isAdmin.value) {
                    activeTab.value = 'monitor';
                    dataQueryForm.value.category = 'users';
                } else if (isTeacher.value) {
                    activeTab.value = 'dataCenter';
                    dataQueryForm.value.category = 'questions';
                } else {
                    activeTab.value = 'studentExam';
                    dataQueryForm.value.category = 'examrecords';
                }

                loginForm.value.password = '';
                ElementPlus.ElMessage.success(tr('登录成功', 'Signed in.'));

                await nextTick();
                executeDataQuery();

                if (isStudent.value) {
                    fetchStudentExamPapers();
                }

                if (isAdmin.value) {
                    loadStats();
                    checkDBStatus();
                }
            } catch (err) {
                console.error(tr('登录失败：', 'Sign-in failed:'), err);
                ElementPlus.ElMessage.error(
                    err.response?.data?.message || err.message || tr('登录失败，请检查账号和密码', 'Sign-in failed. Check your username and password.')
                );
            } finally {
                loginLoading.value = false;
            }
        };

        const logout = () => {
            isLogin.value = false;
            isRegisterMode.value = false;
            currentUser.value = {};
            authToken.value = '';
            loginForm.value = { username: '', password: '' };

            managedDataList.value = [];
            dynamicColumns.value = [];
            conflicts.value = [];
            dbStatusList.value = [];
            selectedRows.value = [];
            selectedConflicts.value = [];
            paperList.value = [];
            teacherOptions.value = [];
            studentOptions.value = [];
            paperOptions.value = [];
            savingScoreMap.value = {};
            targetPaperId.value = '';
            dataEditVisible.value = false;
            resetStudentExamState();

            // Keep fixMessages so the locally persisted history survives sign-out.

            stats.value = {
                total_synced: 0,
                total_conflicts: 0,
                total_processed: 0,
                sync_success_rate: 100,
                chart_data: []
            };

            if (myChart) {
                myChart.dispose();
                myChart = null;
            }

            ElementPlus.ElMessage.success(tr('已安全登出', 'Signed out.'));
        };

        // 5. Data queries
        const normalizePaperList = list =>
            (Array.isArray(list) ? list : []).map(paper => ({
                ...paper,
                questions: Array.isArray(paper.questions)
                    ? paper.questions.map(q => ({
                        ...q,
                        AssignedScore: Number(q.AssignedScore ?? q.assignedscore ?? 0)
                    }))
                    : []
            }));

        const executeDataQuery = async () => {
            dataLoading.value = true;

            try {
                const res = await api.post('/api/data/manage/query', dataQueryForm.value);

                if (res.data && Array.isArray(res.data.list)) {
                    managedDataList.value = dataQueryForm.value.category === 'exampapers'
                        ? normalizePaperList(res.data.list)
                        : res.data.list;
                    dynamicColumns.value = Array.isArray(res.data.columns) ? res.data.columns : [];

                    if (dataQueryForm.value.category === 'questions') {
                        fetchPaperList();
                    }
                } else {
                    managedDataList.value = [];
                    dynamicColumns.value = [];
                }
            } catch (err) {
                console.error(tr('数据查询失败：', 'Could not load data:'), err);
                managedDataList.value = [];
                dynamicColumns.value = [];
                ElementPlus.ElMessage.error(
                    err.response?.data?.message || err.response?.data?.error || err.message || tr('数据加载失败，请检查后端接口', 'Could not load the requested data.')
                );
            } finally {
                dataLoading.value = false;
            }
        };

        const fetchPaperList = async () => {
            try {
                const res = await api.post('/api/data/manage/query', {
                    category: 'exampapers',
                    keyword: ''
                });
                paperList.value = normalizePaperList(res.data?.list);
            } catch (err) {
                paperList.value = [];
                console.error(tr('加载试卷列表失败：', 'Could not load exams:'), err);
            }
        };

        const fetchTeacherList = async () => {
            try {
                const res = isDemo ? await api.get('/api/data/options') : await api.post('/api/data/manage/query', {
                    category: 'users',
                    keyword: ''
                });
                const responseList = isDemo ? res.data?.teachers : res.data?.list;
                const list = Array.isArray(responseList) ? responseList : [];

                teacherOptions.value = list
                    .filter(user => isDemo || Number(user.RoleID ?? user.roleid) === 2)
                    .map(user => ({
                        UserID: Number(user.UserID ?? user.userid),
                        RealName: user.RealName || user.realname || user.Username || user.username || tr('未命名教师', 'Unnamed teacher')
                    }));
            } catch (err) {
                teacherOptions.value = [];
                console.error(tr('加载教师列表失败：', 'Could not load teachers:'), err);
                ElementPlus.ElMessage.error(tr('无法加载教师列表', 'Could not load teachers.'));
            }
        };

        const fetchStudentOptions = async () => {
            try {
                const res = await api.get('/api/data/options');
                const students = Array.isArray(res.data?.students) ? res.data.students : [];

                studentOptions.value = students.map(user => ({
                    UserID: Number(user.userid ?? user.UserID),
                    RealName: user.realname || user.RealName || tr('未命名学生', 'Unnamed student')
                }));
            } catch (err) {
                studentOptions.value = [];
                console.error(tr('加载学生列表失败：', 'Could not load students:'), err);
                ElementPlus.ElMessage.error(tr('无法加载学生列表', 'Could not load students.'));
                throw err;
            }
        };

        const fetchPaperOptions = async () => {
            try {
                const res = await api.get('/api/data/options');
                const papers = Array.isArray(res.data?.papers) ? res.data.papers : [];

                paperOptions.value = papers.map(paper => ({
                    PaperID: Number(paper.paperid ?? paper.PaperID),
                    PaperName: paper.papername || paper.PaperName || tr('未命名试卷', 'Untitled exam'),
                    TotalScore: Number(paper.totalscore ?? paper.TotalScore ?? 100)
                }));
            } catch (err) {
                paperOptions.value = [];
                console.error(tr('加载试卷选项失败：', 'Could not load exam options:'), err);
            }
        };

        // 6. Create and edit forms
        const showAddDialog = async () => {
            editType.value = 'add';
            const category = dataQueryForm.value.category;
            const currentUserId = Number(currentUser.value.UserID || currentUser.value.userid);

            editForm.value = {
                Username: '',
                RealName: '',
                Email: '',
                Password: '',
                RoleID: 3,
                QuestionText: '',
                Subject: '',
                CorrectAnswer: '',
                OptionA: '',
                OptionB: '',
                OptionC: '',
                OptionD: '',
                QuestionType: 1,
                Difficulty: 3,
                Score: 0,
                UserID: '',
                PaperID: '',
                TotalScore: 100,
                Duration: 90,
                IsPublished: 0,
                CreatedBy: currentUserId
            };

            if (category === 'examrecords') {
                await Promise.allSettled([fetchStudentOptions(), fetchPaperOptions()]);
            } else if (['questions', 'exampapers'].includes(category)) {
                await fetchTeacherList();
            }

            dataEditVisible.value = true;
        };

        const handleEdit = async row => {
            editType.value = 'edit';
            const category = dataQueryForm.value.category;

            if (category === 'examrecords') {
                await Promise.allSettled([fetchStudentOptions(), fetchPaperOptions()]);
            } else if (['questions', 'exampapers'].includes(category)) {
                await fetchTeacherList();
            }

            const copied = JSON.parse(JSON.stringify(row));
            if (category === 'users') {
                copied.Password = '';
                delete copied.password;
            }

            editForm.value = copied;

            if (category === 'examrecords') {
                editForm.value.UserID = Number(row.UserID ?? row.userid ?? '') || '';
                editForm.value.PaperID = Number(row.PaperID ?? row.paperid ?? '') || '';
            } else if (category === 'exampapers') {
                const dur = Number(row.Duration ?? row.duration ?? 90);
                editForm.value.Duration = Number.isFinite(dur) && dur > 0 ? dur : 90;
                editForm.value.IsPublished = Number(row.IsPublished ?? row.ispublished ?? 0);
            }

            dataEditVisible.value = true;
        };

        const submitDataChange = async () => {
            const category = dataQueryForm.value.category;
            const payload = { ...editForm.value };

            if (category === 'users') {
                if (!String(payload.Username || '').trim() && editType.value === 'add') {
                    ElementPlus.ElMessage.warning(tr('请输入用户名', 'Enter a username.'));
                    return;
                }
                if (!String(payload.RealName || '').trim()) {
                    ElementPlus.ElMessage.warning(tr('请输入真实姓名', 'Enter a full name.'));
                    return;
                }
                if (editType.value === 'add') {
                    const pwd = String(payload.Password || '');
                    if (!pwd.trim()) {
                        ElementPlus.ElMessage.warning(tr('新增用户时必须设置登录密码', 'Enter a password for the new account.'));
                        return;
                    }
                    if (pwd.length < 8 || pwd.length > 128 || !/[A-Za-z]/.test(pwd) || !/\d/.test(pwd)) {
                        ElementPlus.ElMessage.warning(tr('密码需为 8-128 位且同时包含字母和数字', 'Use a password of 8–128 characters with letters and digits.'));
                        return;
                    }
                }
                if (editType.value === 'edit' && !String(payload.Password || '').trim()) {
                    delete payload.Password;
                    delete payload.password;
                }
                if (payload.RoleID !== undefined) payload.RoleID = Number(payload.RoleID);
            }

            if (category === 'questions') {
                if (!String(payload.QuestionText || '').trim()) {
                    ElementPlus.ElMessage.warning(tr('请输入题目内容', 'Enter the question text.'));
                    return;
                }
                if (!String(payload.Subject || '').trim()) {
                    ElementPlus.ElMessage.warning(tr('请输入科目名称', 'Enter the subject.'));
                    return;
                }
                payload.QuestionType = Number(payload.QuestionType);
                payload.Difficulty = Number(payload.Difficulty);
                payload.CreatedBy = Number(payload.CreatedBy);
            }

            if (category === 'exampapers') {
                if (!String(payload.PaperName || '').trim() || !String(payload.Subject || '').trim()) {
                    ElementPlus.ElMessage.warning(tr('请填写试卷名称和考试科目', 'Enter the exam title and subject.'));
                    return;
                }
                payload.TotalScore = Number(payload.TotalScore);
                payload.Duration = Number(payload.Duration || 90);
                if (!Number.isFinite(payload.Duration) || payload.Duration <= 0) {
                    ElementPlus.ElMessage.warning(tr('考试时长必须大于 0 分钟', 'The exam time limit must be greater than 0 minutes.'));
                    return;
                }
                payload.IsPublished = Number(payload.IsPublished ? 1 : 0);
                payload.CreatedBy = Number(payload.CreatedBy);
            }

            if (category === 'examrecords') {
                if (!payload.UserID || !payload.PaperID) {
                    ElementPlus.ElMessage.warning(tr('请选择学生和试卷', 'Select a student and an exam.'));
                    return;
                }
                payload.UserID = Number(payload.UserID);
                payload.PaperID = Number(payload.PaperID);
                payload.Score = Number(payload.Score);
                if (payload.Score < 0 || payload.Score > selectedPaperTotalScore.value) {
                    ElementPlus.ElMessage.warning(tr(`成绩应在 0 到 ${selectedPaperTotalScore.value} 之间`, `Enter a score between 0 and ${selectedPaperTotalScore.value}.`));
                    return;
                }
            }

            if (category !== 'users') {
                delete payload.Password;
                delete payload.password;
            }

            const path = editType.value === 'add'
                ? '/api/data/manage/add'
                : '/api/data/manage/update';

            submitLoading.value = true;
            try {
                await api.post(path, { category, data: payload });
                ElementPlus.ElMessage.success(tr('操作成功', 'Record saved.'));
                dataEditVisible.value = false;
                if (isDemo) dataQueryForm.value.keyword = '';
                await executeDataQuery();
            } catch (err) {
                console.error(tr('提交数据失败：', 'Could not save the record:'), err);
                ElementPlus.ElMessage.error(
                    err.response?.data?.error || err.response?.data?.message || err.message || tr('保存失败，请检查数据约束或后端接口', 'Could not save the record.')
                );
            } finally {
                submitLoading.value = false;
            }
        };

        const hasPaperExamRecords = async paperId => {
            try {
                const res = await api.post('/api/data/manage/query', {
                    category: 'examrecords',
                    keyword: ''
                });
                const list = Array.isArray(res.data?.list) ? res.data.list : [];
                return list.some(rec => Number(rec.PaperID ?? rec.paperid) === Number(paperId));
            } catch (err) {
                console.warn(tr('检查试卷成绩记录失败，默认允许继续撤回：', 'Could not verify score records before unpublishing:'), err);
                return false;
            }
        };

        const togglePaperPublish = async row => {
            const paperId = Number(row.PaperID ?? row.paperid);
            if (!paperId) {
                ElementPlus.ElMessage.warning(tr('找不到试卷编号', 'Exam ID not found.'));
                return;
            }
            const currentPublished = Number(row.IsPublished ?? row.ispublished ?? 0);
            const nextPublished = currentPublished === 1 ? 0 : 1;

            if (nextPublished === 0) {
                const hasRecords = await hasPaperExamRecords(paperId);
                if (hasRecords) {
                    try {
                        await ElementPlus.ElMessageBox.confirm(
                            tr('该试卷已有考试记录，撤回后将停止作答但保留现有成绩，是否继续？', 'Unpublish this exam? Existing scores will be kept.'),
                            tr('撤回确认', 'Unpublish exam?'),
                            {
                                confirmButtonText: tr('确定撤回', 'Unpublish'),
                                cancelButtonText: tr('取消', 'Cancel'),
                                type: 'warning'
                            }
                        );
                    } catch (err) {
                        if (err === 'cancel' || err === 'close') return;
                    }
                }
            }

            try {
                await api.post('/api/data/manage/update', {
                    category: 'exampapers',
                    data: {
                        PaperID: paperId,
                        IsPublished: nextPublished
                    }
                });
                ElementPlus.ElMessage.success(nextPublished === 1 ? tr('试卷已发布', 'Exam published.') : tr('试卷已撤回，现有成绩已保留', 'Exam unpublished. Existing scores were kept.'));
                await executeDataQuery();
            } catch (err) {
                console.error(tr('切换试卷发布状态失败：', 'Could not change the exam publication status:'), err);
                ElementPlus.ElMessage.error(
                    err.response?.data?.error || err.response?.data?.message || err.message || tr('操作失败', 'The action could not be completed.')
                );
            }
        };

        // 7. Exam paper question management
        const getScoreRowKey = (paperRow, questionRow) => {
            const paperId = Number(
                questionRow?.PaperID ?? questionRow?.paperid ?? paperRow?.PaperID ?? paperRow?.paperid ?? 0
            );
            const questionId = Number(questionRow?.QuestionID ?? questionRow?.questionid ?? 0);
            return `${paperId}_${questionId}`;
        };

        const handleUpdateQuestionScore = async (paperRow, questionRow) => {
            const paperId = Number(
                questionRow?.PaperID ?? questionRow?.paperid ?? paperRow?.PaperID ?? paperRow?.paperid
            );
            const questionId = Number(questionRow?.QuestionID ?? questionRow?.questionid);
            const score = Number(questionRow?.AssignedScore);

            if (!paperId || !questionId) {
                ElementPlus.ElMessage.warning(tr('缺少试卷编号或题目编号', 'The exam or question ID is missing.'));
                return;
            }
            if (!Number.isFinite(score) || score <= 0) {
                ElementPlus.ElMessage.warning(tr('题目分值必须大于 0', 'Question points must be greater than 0.'));
                return;
            }

            const key = getScoreRowKey(paperRow, questionRow);
            savingScoreMap.value[key] = true;
            try {
                await api.post('/api/data/manage/update_question_score', {
                    paper_id: paperId,
                    question_id: questionId,
                    assigned_score: score
                });
                ElementPlus.ElMessage.success(tr('题目分值已保存', 'Question points saved.'));
                await executeDataQuery();
                await fetchPaperList();
            } catch (err) {
                console.error(tr('保存题目分值失败：', 'Could not save the question points:'), err);
                ElementPlus.ElMessage.error(
                    err.response?.data?.error || err.response?.data?.message || err.message || tr('保存题目分值失败', 'Could not save the question points.')
                );
            } finally {
                savingScoreMap.value[key] = false;
            }
        };

        const handleBatchLink = async () => {
            if (!targetPaperId.value) {
                ElementPlus.ElMessage.warning(tr('请先选择目标试卷', 'Choose a target exam.'));
                return;
            }

            const targetPaper = paperList.value.find(
                paper => Number(paper.PaperID || paper.paperid) === Number(targetPaperId.value)
            );
            const existingQuestionIds = (targetPaper?.questions || []).map(
                question => Number(question.QuestionID || question.questionid)
            );
            const selectedIds = selectedRows.value
                .map(row => Number(row.QuestionID || row.questionid))
                .filter(id => Number.isFinite(id) && id > 0);

            if (selectedIds.length === 0) {
                ElementPlus.ElMessage.warning(tr('请先选择要新增的题目', 'Select questions to add.'));
                return;
            }

            const uniqueSelectedIds = [...new Set(selectedIds)];
            const duplicateIds = uniqueSelectedIds.filter(id => existingQuestionIds.includes(id));
            const newIds = uniqueSelectedIds.filter(id => !existingQuestionIds.includes(id));

            if (newIds.length === 0) {
                ElementPlus.ElMessage.info(tr('所选题目已全部存在于目标试卷中', 'All selected questions are already on this exam.'));
                return;
            }

            if (duplicateIds.length > 0) {
                ElementPlus.ElMessage.warning(tr(`所选题目中有 ${duplicateIds.length} 道已在试卷中，已自动过滤。`, `Skipped ${duplicateIds.length} questions already on the exam.`));
            }

            try {
                await api.post('/api/data/manage/link_questions', {
                    paper_id: Number(targetPaperId.value),
                    question_ids: newIds
                });
                ElementPlus.ElMessage.success(tr(`成功新增 ${newIds.length} 道新题目`, `Questions added: ${newIds.length}.`));
                targetPaperId.value = '';
                selectedRows.value = [];
                await executeDataQuery();
                await fetchPaperList();
            } catch (err) {
                console.error(tr('试题关联失败：', 'Could not add questions to the exam:'), err);
                ElementPlus.ElMessage.error(
                    err.response?.data?.error ||
                    err.response?.data?.message ||
                    err.message ||
                    tr('关联失败', 'Could not add questions to the exam.')
                );
            }
        };

        const handleRemoveLink = async (paperRow, questionRow) => {
            const paperId = Number(
                questionRow?.PaperID ?? questionRow?.paperid ?? paperRow?.PaperID ?? paperRow?.paperid
            );
            const questionId = Number(questionRow?.QuestionID ?? questionRow?.questionid);

            if (!paperId || !questionId) {
                ElementPlus.ElMessage.warning(tr('缺少试卷编号或题目编号', 'The exam or question ID is missing.'));
                return;
            }

            try {
                await ElementPlus.ElMessageBox.confirm(
                    tr('确定将该题从试卷中移除吗？', 'Remove this question from the exam?'),
                    tr('移除确认', 'Remove question?'),
                    { confirmButtonText: tr('确定', 'Confirm'), cancelButtonText: tr('取消', 'Cancel'), type: 'warning' }
                );

                await api.post('/api/data/manage/remove_link', {
                    paper_id: paperId,
                    question_id: questionId
                });
                ElementPlus.ElMessage.success(tr('移除成功', 'Question removed.'));
                await executeDataQuery();
                await fetchPaperList();
            } catch (err) {
                if (err === 'cancel' || err === 'close') return;
                console.error(tr('移除试题关联失败：', 'Could not remove the question:'), err);
                ElementPlus.ElMessage.error(err.response?.data?.error || err.response?.data?.message || err.message || tr('移除失败', 'Could not remove the question.'));
            }
        };

        // 8. Synchronization monitoring and message history
        const loadStats = async () => {
            try {
                const res = await api.get('/api/report/stats');
                stats.value = {
                    ...stats.value,
                    ...(res.data || {}),
                    chart_data: Array.isArray(res.data?.chart_data) ? res.data.chart_data : []
                };
                await nextTick();
                initChart(stats.value);
            } catch (err) {
                console.error(tr('获取同步统计失败：', 'Could not load synchronization statistics:'), err);
                ElementPlus.ElMessage.warning(tr('同步统计暂不可用；请确认后端监控接口已配置', 'Sync statistics are temporarily unavailable.'));
            }

            try {
                const res = await api.get('/api/sync/conflicts');
                const list = Array.isArray(res.data?.list) ? res.data.list : [];
                conflicts.value = list.map(item => ({
                    ...item,
                    LogID: item.LogID ?? item.logid,
                    TableName: item.TableName ?? item.tablename,
                    OperationType: item.OperationType ?? item.operationtype,
                    TargetDB: item.TargetDB ?? item.targetdb,
                    ChangeTime: item.ChangeTime ?? item.changetime,
                    ErrorMessage: item.ErrorMessage ?? item.errormessage,
                    ChangeData: item.ChangeData ?? item.changedata
                }));
            } catch (err) {
                conflicts.value = [];
                console.error(tr('获取冲突列表失败：', 'Could not load the conflict list:'), err);
            }
        };

        const initChart = data => {
            const chartDom = document.getElementById('pieChart');
            if (!chartDom || typeof echarts === 'undefined') return;

            if (!myChart) myChart = echarts.init(chartDom);

            myChart.setOption({
                tooltip: { trigger: 'item' },
                legend: { bottom: 0 },
                series: [{
                    type: 'pie',
                    radius: ['40%', '70%'],
                    data: Array.isArray(data.chart_data) ? data.chart_data : []
                }]
            });
        };

        const checkDBStatus = async () => {
            try {
                const res = await api.get('/api/sys/db_status');
                dbStatusList.value = Array.isArray(res.data) ? res.data : [];
            } catch (err) {
                console.error(tr('获取数据库状态失败：', 'Could not load the database status:'), err);
                dbStatusList.value = [
                    { name: 'MySQL', status: 'offline', type: 'danger' },
                    { name: 'PostgreSQL', status: 'offline', type: 'danger' },
                    { name: 'SQL Server', status: 'offline', type: 'danger' }
                ];
            }
        };

        const formatConflictTarget = row => {
            const table = row?.TableName || tr('未知表', 'Unknown table');
            const logId = row?.LogID ?? '-';
            const recId = row?.RecordID ?? '-';
            const src = row?.SourceDB || '';
            const dst = row?.TargetDB || tr('未知库', 'Unknown database');
            return src
                ? `${table} (LogID=${logId}, ID=${recId}) ${src} → ${dst}`
                : `${table} (LogID=${logId}, ID=${recId}) → ${dst}`;
        };

        const manualFix = async (row, action) => {
            const targetDesc = formatConflictTarget(row);
            try {
                const res = await api.post('/api/conflicts/resolve', {
                    log_id: row.LogID,
                    target_db: row.TargetDB,
                    source_db: row.SourceDB,
                    action
                });
                const defaultMsg = action === 'force_sync' ? tr('已修复并写入目标库', 'The change was applied to the target database.') : tr('已提交忽略请求', 'The conflict was ignored.');
                const finalMsg = res.data?.message || defaultMsg;
                ElementPlus.ElMessage.success(finalMsg);
                pushFixMessage({
                    type: 'success',
                    target: targetDesc,
                    message: finalMsg
                });
                await loadStats();
            } catch (err) {
                console.error(tr('冲突处理失败：', 'Could not resolve the conflict:'), err);
                const errMsg = err.response?.data?.error || err.response?.data?.message || err.message || tr('操作失败', 'The action could not be completed.');
                ElementPlus.ElMessage.error(errMsg);
                pushFixMessage({
                    type: 'error',
                    target: targetDesc,
                    message: errMsg
                });
            }
        };

        const handleDataSelectionChange = val => { selectedRows.value = val; };
        const handleConflictSelectionChange = val => { selectedConflicts.value = val; };

        const batchResolve = async () => {
            if (selectedConflicts.value.length === 0) {
                ElementPlus.ElMessage.warning(tr('请至少勾选一条冲突记录', 'Select at least one conflict.'));
                return;
            }

            try {
                await ElementPlus.ElMessageBox.confirm(
                    tr(`确定要对选中的 ${selectedConflicts.value.length} 项进行批量强制同步吗？`, `Force sync the ${selectedConflicts.value.length} selected changes?`),
                    tr('批量操作', 'Batch action')
                );

                const rowsToFix = [...selectedConflicts.value];
                const results = await Promise.allSettled(
                    rowsToFix.map(row => api.post('/api/conflicts/resolve', {
                        log_id: row.LogID,
                        target_db: row.TargetDB,
                        source_db: row.SourceDB,
                        action: 'force_sync'
                    }))
                );

                let succeeded = 0;
                let failed = 0;
                results.forEach((result, idx) => {
                    const row = rowsToFix[idx];
                    const targetDesc = formatConflictTarget(row);
                    if (result.status === 'fulfilled') {
                        succeeded += 1;
                        pushFixMessage({
                            type: 'success',
                            target: targetDesc,
                            message: result.value?.data?.message || tr('批量强制同步成功', 'Selected changes synchronized.')
                        });
                    } else {
                        failed += 1;
                        const err = result.reason;
                        pushFixMessage({
                            type: 'error',
                            target: targetDesc,
                            message: err?.response?.data?.error || err?.response?.data?.message || err?.message || tr('批量强制同步失败', 'Could not synchronize a selected change.')
                        });
                    }
                });

                ElementPlus.ElMessage[failed ? 'warning' : 'success'](
                    tr(`批量请求完成：成功 ${succeeded} 条，失败 ${failed} 条`, `Batch complete. Succeeded: ${succeeded}. Failed: ${failed}.`)
                );
                await loadStats();
            } catch (err) {
                if (err === 'cancel' || err === 'close') return;
                console.error(tr('批量强制同步失败：', 'Could not force synchronization for the selection:'), err);
                ElementPlus.ElMessage.error(tr('批量操作失败', 'Could not complete the batch action.'));
            }
        };

        const batchIgnoreAll = async () => {
            if (selectedConflicts.value.length === 0) {
                ElementPlus.ElMessage.warning(tr('请勾选需要忽略的记录', 'Select conflicts to ignore.'));
                return;
            }

            try {
                await ElementPlus.ElMessageBox.confirm(
                    tr('忽略后系统将不再同步这些变更，确定吗？', 'Ignore these conflicts? The selected changes will be skipped.'),
                    tr('批量忽略', 'Ignore selected conflicts')
                );

                const rowsToIgnore = [...selectedConflicts.value];
                const results = await Promise.allSettled(
                    rowsToIgnore.map(row => api.post('/api/conflicts/resolve', {
                        log_id: row.LogID,
                        target_db: row.TargetDB,
                        source_db: row.SourceDB,
                        action: 'ignore'
                    }))
                );

                let succeeded = 0;
                let failed = 0;
                results.forEach((result, idx) => {
                    const row = rowsToIgnore[idx];
                    const targetDesc = formatConflictTarget(row);
                    if (result.status === 'fulfilled') {
                        succeeded += 1;
                        pushFixMessage({
                            type: 'success',
                            target: targetDesc,
                            message: result.value?.data?.message || tr('已忽略该冲突', 'Conflict ignored.')
                        });
                    } else {
                        failed += 1;
                        const err = result.reason;
                        pushFixMessage({
                            type: 'error',
                            target: targetDesc,
                            message: err?.response?.data?.error || err?.response?.data?.message || err?.message || tr('忽略失败', 'Could not ignore the conflict.')
                        });
                    }
                });

                ElementPlus.ElMessage[failed ? 'warning' : 'success'](
                    tr(`批量忽略完成：成功 ${succeeded} 条，失败 ${failed} 条`, `Ignore complete. Succeeded: ${succeeded}. Failed: ${failed}.`)
                );
                await loadStats();
            } catch (err) {
                if (err === 'cancel' || err === 'close') return;
                console.error(tr('批量忽略失败：', 'Could not ignore the selected conflicts:'), err);
                ElementPlus.ElMessage.error(tr('批量忽略失败', 'Could not ignore the selected conflicts.'));
            }
        };

        // 9. Permission-based display and data actions
        const shouldShowColumn = prop => {
            const hiddenColumns = [
                'password', 'userid', 'roleid', 'createdby', 'paperid',
                'questionid', 'recordid', 'link_id'
            ];
            return !hiddenColumns.includes(String(prop || '').toLowerCase());
        };

        const canEdit = row => {
            const category = dataQueryForm.value.category;
            const currentUserId = String(currentUser.value.UserID ?? currentUser.value.userid ?? '');

            if (isAdmin.value) return true;

            if (isTeacher.value) {
                if (category === 'users') {
                    return String(row.UserID ?? row.userid ?? '') === currentUserId;
                }
                if (category === 'examrecords') return true;
                return String(row.CreatedBy ?? row.createdby ?? '') === currentUserId;
            }

            if (isStudent.value) {
                return category === 'users' && String(row.UserID ?? row.userid ?? '') === currentUserId;
            }

            return false;
        };

        const canDelete = row => {
            const category = dataQueryForm.value.category;
            const currentUserId = String(currentUser.value.UserID ?? currentUser.value.userid ?? '');

            if (isAdmin.value) return true;

            if (isTeacher.value) {
                if (category === 'users') return false;
                if (category === 'examrecords') return true;
                return String(row.CreatedBy ?? row.createdby ?? '') === currentUserId;
            }

            return false;
        };

        const toggleUserStatus = async row => {
            const currentStatus = row.IsActive ?? row.isactive;
            const newStatus = Number(currentStatus) === 1 ? 0 : 1;
            const safeRow = { ...row, IsActive: newStatus };
            delete safeRow.Password;
            delete safeRow.password;

            try {
                await api.post('/api/data/manage/update', {
                    category: 'users',
                    data: safeRow
                });
                ElementPlus.ElMessage.success(newStatus === 1 ? tr('账号已启用', 'Account enabled.') : tr('账号已停用', 'Account disabled.'));
                await executeDataQuery();
            } catch (err) {
                console.error(tr('修改账号状态失败：', 'Could not change the account status:'), err);
                ElementPlus.ElMessage.error(err.response?.data?.error || err.response?.data?.message || err.message || tr('操作失败', 'The action could not be completed.'));
            }
        };

        const handleDelete = async row => {
            const category = dataQueryForm.value.category;
            const rawId = category === 'examrecords'
                ? (row.RecordID ?? row.recordid ?? row.ExamRecordID ?? row.examrecordid ?? row.ID ?? row.id)
                : category === 'questions'
                    ? (row.QuestionID ?? row.questionid ?? row.ID ?? row.id)
                    : category === 'exampapers'
                        ? (row.PaperID ?? row.paperid ?? row.ID ?? row.id)
                        : category === 'users'
                            ? (row.UserID ?? row.userid ?? row.ID ?? row.id)
                            : (row.RecordID ?? row.recordid ?? row.QuestionID ?? row.questionid ??
                                row.PaperID ?? row.paperid ?? row.UserID ?? row.userid ?? row.ID ?? row.id);

            const parsedId = Number(rawId);
            const id = Number.isInteger(parsedId) && parsedId > 0 ? parsedId : rawId;

            if (id === undefined || id === null || String(id).trim() === '') {
                ElementPlus.ElMessage.warning(tr('找不到待删除记录的主键', 'Record ID not found.'));
                return;
            }

            const labelMap = {
                questions: tr('试题', 'question'),
                exampapers: tr('试卷', 'exam'),
                examrecords: tr('成绩记录', 'score record'),
                users: tr('用户', 'user')
            };

            try {
                await ElementPlus.ElMessageBox.confirm(
                    tr(`确定要删除该${labelMap[category] || '记录'}吗？`, `Delete this ${labelMap[category] || 'record'}?`),
                    tr('删除确认', 'Delete record?'),
                    {
                        confirmButtonText: tr('确定', 'Confirm'),
                        cancelButtonText: tr('取消', 'Cancel'),
                        type: 'warning'
                    }
                );

                await api.post('/api/data/manage/delete', { category, id });
                ElementPlus.ElMessage.success(tr('删除成功', 'Record deleted.'));
                await executeDataQuery();
            } catch (err) {
                if (err === 'cancel' || err === 'close') return;
                console.error(tr('删除失败：', 'Could not delete the record:'), err);
                ElementPlus.ElMessage.error(
                    err.response?.data?.error || err.response?.data?.message || err.message || tr('删除失败', 'Could not delete the record.')
                );
            }
        };

        // 10. Conflict error display helpers
        const getErrorCode = msg => {
            const text = String(msg || '').toLowerCase();
            if (text.includes('1451') || text.includes('foreign key')) return 'ERR_FOREIGN_KEY_CONSTRAINT';
            if (text.includes('1062') || text.includes('duplicate')) return 'ERR_DUPLICATE_ENTRY';
            if (text.includes('1048') || text.includes('cannot be null')) return 'ERR_COLUMN_CANNOT_BE_NULL';
            return 'ERR_DATABASE_SYNC_FAILED';
        };

        const formatHumanMessage = msg => {
            if (!msg) return tr('未知异常', 'Unknown error.');
            const lower = String(msg).toLowerCase();
            if (lower.includes('1451') || lower.includes('foreign key')) {
                return tr('数据一致性错误：该记录正被其他数据表引用。请先处理关联关系。', 'Another table references this record.');
            }
            if (lower.includes('1062') || lower.includes('duplicate')) {
                return tr('主键或唯一键冲突：目标数据库中已存在相同键值的记录。', 'A record with this key already exists in the target database.');
            }
            if (lower.includes('delete') && lower.includes('questions')) {
                return tr('删除操作被拦截：该题目可能仍被试卷引用。', 'The question may still be used in an exam.');
            }
            return tr('交易执行失败：请检查数据库连接、SQL 执行结果或数据约束。', 'The database transaction failed.');
        };

        // 11. Chart resizing and component cleanup
        const handleWindowResize = () => {
            if (myChart) myChart.resize();
        };

        onMounted(() => {
            window.addEventListener('resize', handleWindowResize);
        });

        onBeforeUnmount(() => {
            stopExamTimer();
            window.removeEventListener('resize', handleWindowResize);
            if (myChart) {
                myChart.dispose();
                myChart = null;
            }
        });

        return {
            isLogin,
            apiUnavailable,
            isDemo,
            tr,
            loginLoading,
            submitLoading,
            currentUser,
            loginForm,
            activeTab,
            handleLogin,
            logout,
            isAdmin,
            isTeacher,
            isStudent,
            stats,
            conflicts,
            fixMessages,
            clearFixMessages,
            dataLoading,
            managedDataList,
            dynamicColumns,
            dataQueryForm,
            executeDataQuery,
            dataEditVisible,
            editType,
            editForm,
            showAddDialog,
            handleEdit,
            submitDataChange,
            togglePaperPublish,
            savingScoreMap,
            getScoreRowKey,
            handleUpdateQuestionScore,
            handleDelete,
            toggleUserStatus,
            dbStatusList,
            shouldShowColumn,
            teacherOptions,
            canEdit,
            canDelete,
            studentOptions,
            paperOptions,
            selectedPaperTotalScore,
            handleDataSelectionChange,
            handleConflictSelectionChange,
            selectedRows,
            targetPaperId,
            paperList,
            handleBatchLink,
            handleRemoveLink,
            selectedConflicts,
            batchResolve,
            batchIgnoreAll,
            manualFix,
            loadStats,
            getErrorCode,
            formatHumanMessage,
            isRegisterMode,
            registerLoading,
            registerForm,
            switchAuthMode,
            handleRegister,
            examLoading,
            submittingExam,
            studentExamPapers,
            activeExamPaper,
            examQuestions,
            studentAnswers,
            lastExamResult,
            formattedElapsed,
            answeredCount,
            examProgressPercent,
            isQuestionAnswered,
            fetchStudentExamPapers,
            cancelExamPaper,
            startExamPaper,
            submitStudentExam,
            goToScoreReport
        };
    }
});

let isDemo = servedMode === 'english';
let apiUnavailable = false;

async function mountApp() {
    if (servedMode !== 'english' && servedMode !== 'database') {
        try {
            const { data } = await api.get('/api/demo', { timeout: 2000 });
            if (typeof data?.enabled === 'boolean') {
                isDemo = data.enabled;
            } else if (Array.isArray(data?.accounts)) {
                // Recognize the API response from an already-running local backend.
                isDemo = data.accounts.length > 0;
            } else {
                apiUnavailable = true;
            }
        } catch {
            apiUnavailable = true;
        }
    }
    document.documentElement.lang = isDemo ? 'en' : 'zh-CN';
    document.title = isDemo ? 'Exam Data Management Platform' : '考试数据管理平台';
    app.use(ElementPlus).mount('#app');
}

mountApp();