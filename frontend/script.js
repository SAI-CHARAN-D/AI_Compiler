/**
 * AI Compiler Dashboard Frontend Logic
 */

document.addEventListener('DOMContentLoaded', () => {
    // State variables
    let parentCompileId = null;
    let isCompiling = false;

    // DOM Elements
    const promptInput = document.getElementById('promptInput');
    const compileBtn = document.getElementById('compileBtn');
    const cancelRecompileBtn = document.getElementById('cancelRecompileBtn');
    const recompileBadge = document.getElementById('recompileBadge');
    const parentCompileIdVal = document.getElementById('parentCompileIdVal');
    const editRecompileBtn = document.getElementById('editRecompileBtn');
    const compileIdContainer = document.getElementById('compileIdContainer');
    const currentCompileId = document.getElementById('currentCompileId');
    const welcomePlaceholder = document.getElementById('welcomePlaceholder');
    const panelsContainer = document.getElementById('panelsContainer');

    // Accordion item click handlers
    document.querySelectorAll('.accordion-header').forEach(header => {
        header.addEventListener('click', () => {
            const item = header.parentElement;
            item.classList.toggle('active');
        });
    });

    // Tab switching logic
    function switchTab(tabId) {
        document.querySelectorAll('.tab-nav-btn').forEach(btn => {
            if (btn.getAttribute('data-tab') === tabId) {
                btn.classList.add('active');
            } else {
                btn.classList.remove('active');
            }
        });
        document.querySelectorAll('.tab-pane').forEach(pane => {
            if (pane.id === `tab-${tabId}`) {
                pane.classList.add('active');
            } else {
                pane.classList.remove('active');
            }
        });
    }

    document.querySelectorAll('.tab-nav-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const tabId = btn.getAttribute('data-tab');
            switchTab(tabId);
        });
    });

    // Subtab navigation within Generated Config
    document.querySelectorAll('.subtab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const parent = btn.parentElement;
            parent.querySelectorAll('.subtab-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');

            const contentContainer = btn.closest('.accordion-content');
            contentContainer.querySelectorAll('.subtab-content').forEach(c => c.classList.remove('active'));

            const targetId = btn.getAttribute('data-target');
            const targetContent = document.getElementById(targetId);
            if (targetContent) {
                targetContent.classList.add('active');
            }
        });
    });

    // Cancel Recompile state
    cancelRecompileBtn.addEventListener('click', () => {
        parentCompileId = null;
        recompileBadge.classList.add('hidden');
        parentCompileIdVal.textContent = '-';
    });

    // Trigger Recompile State from active Compile ID
    editRecompileBtn.addEventListener('click', () => {
        const compileIdText = currentCompileId.textContent;
        if (!compileIdText || compileIdText === '-') return;

        parentCompileId = parseInt(compileIdText);
        parentCompileIdVal.textContent = parentCompileId;
        recompileBadge.classList.remove('hidden');
        promptInput.focus();
    });

    // Compile button trigger
    compileBtn.addEventListener('click', handleCompile);

    /**
     * Resolves API URL based on host environment
     */
    function getApiUrl(endpoint) {
        const host = window.location.host;
        // If opened as local file, or running on common dev server ports (not backend 8000), use absolute URL
        if (!host || window.location.protocol === 'file:' || 
            host.includes('5500') || host.includes('3000') || host.includes('5000') || host.includes('8080') || host.includes('5173')) {
            return `http://127.0.0.1:8000${endpoint}`;
        }
        return endpoint;
    }

    /**
     * Handle compilation trigger (regular compile or recompile)
     */
    async function handleCompile() {
        const prompt = promptInput.value.trim();
        if (!prompt) {
            alert('Please enter a description or prompt for the application.');
            return;
        }

        if (isCompiling) return;
        isCompiling = true;

        // Loading UI state
        compileBtn.disabled = true;
        const btnText = compileBtn.querySelector('.btn-text');
        const spinner = compileBtn.querySelector('.spinner');
        if (btnText) btnText.textContent = parentCompileId ? 'Re-compiling...' : 'Compiling...';
        if (spinner) spinner.classList.remove('hidden');

        try {
            let response;
            if (parentCompileId) {
                response = await fetch(getApiUrl('/recompile'), {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        parent_compile_id: parentCompileId,
                        edited_prompt: prompt
                    })
                });
            } else {
                response = await fetch(getApiUrl('/compile'), {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        prompt: prompt
                    })
                });
            }

            if (!response.ok) {
                const errText = await response.text();
                throw new Error(`Server returned error: ${response.status} - ${errText}`);
            }

            const data = await response.json();
            renderResponse(data);

        } catch (error) {
            console.error('Compilation failed:', error);
            alert(`Compilation failed: ${error.message}`);
        } finally {
            isCompiling = false;
            compileBtn.disabled = false;
            if (btnText) btnText.textContent = 'Compile App';
            if (spinner) spinner.classList.add('hidden');
        }
    }

    /**
     * Render the full compilation response data in the dashboard panels
     */
    function renderResponse(data) {
        // Toggle view container states
        welcomePlaceholder.classList.add('hidden');
        panelsContainer.classList.remove('hidden');

        // Compile ID Badge
        compileIdContainer.classList.remove('hidden');
        currentCompileId.textContent = data.compile_id;

        // Reset recompilation state on successful render
        parentCompileId = null;
        recompileBadge.classList.add('hidden');
        parentCompileIdVal.textContent = '-';

        // Render each subsection
        renderRequirements(data.requirements || []);
        renderAssumptions(data.assumptions || []);
        renderConflicts(data.conflicts || []);
        renderIR(data.ir || {});
        renderConfig(data.config || {});
        renderValidation(data.validation || []);
        renderRepairs(data.repairs || []);
        renderTraceability(data.traceability || []);
        renderCoverage(data.coverage || {});
        renderExecution(data.execution || {});
        renderCompileReport(data.compile_report || {});
        renderMetrics(data.metrics || {}, data.validation || [], data.repairs || [], data.coverage || {});

        // Populate Hero Card
        const heroStatus = document.getElementById('heroStatus');
        const heroValidationStatus = document.getElementById('heroValidationStatus');
        
        if (data.status === 'success') {
            heroStatus.textContent = 'Success';
            heroStatus.className = 'hero-badge-status success';
        } else {
            heroStatus.textContent = 'Failed';
            heroStatus.className = 'hero-badge-status fail';
        }
        
        document.getElementById('heroCompileId').textContent = data.compile_id || '-';
        document.getElementById('heroReqsCount').textContent = data.requirements?.length || 0;
        document.getElementById('heroAssumptionsCount').textContent = data.assumptions?.length || 0;
        document.getElementById('heroTablesCount').textContent = data.config?.db?.tables?.length || 0;
        document.getElementById('heroRoutesCount').textContent = data.config?.api?.routes?.length || 0;
        document.getElementById('heroPagesCount').textContent = data.config?.ui?.pages?.length || 0;
        
        const covPct = data.coverage?.coverage_pct ?? 0;
        document.getElementById('heroCoveragePct').textContent = `${covPct}%`;
        
        const hasValidationErrors = (data.validation || []).length > 0;
        if (hasValidationErrors) {
            heroValidationStatus.textContent = 'FAIL';
            heroValidationStatus.className = 'hero-badge-status fail';
        } else {
            heroValidationStatus.textContent = 'PASS';
            heroValidationStatus.className = 'hero-badge-status pass';
        }

        // Switch to default tab: Generated App on success, Overview on failure
        if (data.status === 'success') {
            switchTab('generated-app');
        } else {
            switchTab('overview');
        }
    }

    function renderRequirements(requirements) {
        const tbody = document.querySelector('#requirementsTable tbody');
        tbody.innerHTML = '';
        requirements.forEach(req => {
            const tr = document.createElement('tr');
            tr.innerHTML = `<td><strong>${req.id || ''}</strong></td><td>${req.text || ''}</td>`;
            tbody.appendChild(tr);
        });
        document.getElementById('reqsCountBadge').textContent = requirements.length;
    }

    function renderAssumptions(assumptions) {
        const tbody = document.querySelector('#assumptionsTable tbody');
        tbody.innerHTML = '';
        assumptions.forEach(asm => {
            const tr = document.createElement('tr');
            const confidencePct = Math.round((asm.confidence || 0) * 100);
            tr.innerHTML = `
                <td><strong>${asm.id || ''}</strong></td>
                <td>${asm.text || ''}</td>
                <td><span class="badge">${confidencePct}%</span></td>
                <td>${asm.reasoning || '-'}</td>
            `;
            tbody.appendChild(tr);
        });
        document.getElementById('assumptionsCountBadge').textContent = assumptions.length;
    }

    function renderConflicts(conflicts) {
        const tbody = document.querySelector('#conflictsTable tbody');
        tbody.innerHTML = '';
        conflicts.forEach(con => {
            const tr = document.createElement('tr');
            const betweenStr = Array.isArray(con.between) ? con.between.join(', ') : (con.between || '-');
            tr.innerHTML = `
                <td><strong>${con.id || ''}</strong></td>
                <td>${betweenStr}</td>
                <td>${con.issue || ''}</td>
                <td>${con.resolution || ''}</td>
            `;
            tbody.appendChild(tr);
        });
        document.getElementById('conflictsCountBadge').textContent = conflicts.length;
    }

    function renderIR(ir) {
        document.getElementById('irJsonCode').textContent = JSON.stringify(ir, null, 2);
    }

    function renderConfig(config) {
        // DDL SQL
        document.getElementById('dbSqlCode').textContent = config.db?.sql || '';

        // API Routes Table
        const apiBody = document.querySelector('#apiRoutesTable tbody');
        apiBody.innerHTML = '';
        const apiRoutes = config.api?.routes || [];
        apiRoutes.forEach(r => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><span class="badge">${r.method || ''}</span></td>
                <td><code>${r.route || ''}</code></td>
                <td>${r.table || ''}</td>
                <td><code>${r.guard || ''}</code></td>
            `;
            apiBody.appendChild(tr);
        });

        // UI Pages
        document.getElementById('uiPagesCode').textContent = JSON.stringify(config.ui?.pages || [], null, 2);

        // RBAC Roles & Permissions
        document.getElementById('rbacCode').textContent = JSON.stringify(config.rbac || {}, null, 2);

        // Security Rules Table
        const rulesBody = document.querySelector('#rulesTable tbody');
        rulesBody.innerHTML = '';
        const rulesList = config.rules?.rules || [];
        rulesList.forEach(rule => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><strong>${rule.subject || ''}</strong></td>
                <td><code>${rule.action || ''}</code></td>
                <td>${rule.object || ''}</td>
                <td><code>${rule.condition || ''}</code></td>
            `;
            rulesBody.appendChild(tr);
        });
    }

    function renderValidation(validation) {
        const valBadge = document.getElementById('validationBadge');
        const noValErrors = document.getElementById('noValidationErrors');
        const valErrorsTable = document.getElementById('validationErrorsTable');
        const valErrorsBody = valErrorsTable.querySelector('tbody');

        valErrorsBody.innerHTML = '';
        if (validation.length === 0) {
            valBadge.textContent = 'PASS';
            valBadge.className = 'header-badge pass';
            noValErrors.classList.remove('hidden');
            valErrorsTable.classList.add('hidden');
        } else {
            valBadge.textContent = `${validation.length} FAIL`;
            valBadge.className = 'header-badge fail';
            noValErrors.classList.add('hidden');
            valErrorsTable.classList.remove('hidden');

            validation.forEach(err => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><code>${err.check || ''}</code></td>
                    <td><span class="badge" style="border-color: ${err.severity === 'error' ? 'var(--error)' : 'var(--warning)'}; color: ${err.severity === 'error' ? 'var(--error)' : 'var(--warning)'}">${err.severity || ''}</span></td>
                    <td>${err.detail || ''}</td>
                    <td><code>${err.target || ''}</code></td>
                `;
                valErrorsBody.appendChild(tr);
            });
        }
    }

    function renderRepairs(repairs) {
        const repBadge = document.getElementById('repairsCountBadge');
        const noRepBox = document.getElementById('noRepairsBox');
        const repList = document.getElementById('repairsList');

        repBadge.textContent = repairs.length;
        repList.innerHTML = '';
        if (repairs.length === 0) {
            noRepBox.classList.remove('hidden');
            repList.classList.add('hidden');
        } else {
            noRepBox.classList.add('hidden');
            repList.classList.remove('hidden');
            repairs.forEach(rep => {
                const li = document.createElement('li');
                li.textContent = rep;
                repList.appendChild(li);
            });
        }
    }

    function renderTraceability(traceability) {
        const artifactsContainer = document.getElementById('traceabilityArtifacts');
        const detailsCard = document.getElementById('traceabilityDetailsCard');

        artifactsContainer.innerHTML = '';
        detailsCard.innerHTML = '<div class="empty-state">Select an artifact on the left to inspect traceability</div>';

        if (traceability.length === 0) {
            artifactsContainer.innerHTML = '<div class="empty-state">No traceability data available</div>';
        } else {
            traceability.forEach(entry => {
                const item = document.createElement('div');
                item.className = 'artifact-item';
                item.textContent = entry.artifact;
                item.addEventListener('click', () => {
                    // Update active item styles
                    artifactsContainer.querySelectorAll('.artifact-item').forEach(el => el.classList.remove('active'));
                    item.classList.add('active');

                    // Populate detail views
                    const reqVal = entry.origin_requirement || 'None';
                    const assVal = entry.origin_assumption || 'None';
                    const confPct = Math.round((entry.confidence || 0) * 100);

                    detailsCard.innerHTML = `
                        <div class="trace-title">${entry.artifact}</div>
                        <div class="trace-section">
                            <div class="trace-section-label">Origin Requirement</div>
                            <div class="trace-section-value">${reqVal}</div>
                        </div>
                        <div class="trace-section">
                            <div class="trace-section-label">Origin Assumption</div>
                            <div class="trace-section-value">${assVal}</div>
                        </div>
                        <div class="trace-section">
                            <div class="trace-section-label">Confidence</div>
                            <div class="trace-section-value">${confPct}%</div>
                            <div class="trace-confidence-bar">
                                <div class="trace-confidence-fill" style="width: ${confPct}%;"></div>
                            </div>
                        </div>
                    `;
                });
                artifactsContainer.appendChild(item);
            });
        }
    }

    function renderCoverage(coverage) {
        const covPctBadge = document.getElementById('coveragePctBadge');
        const covBarFill = document.getElementById('coverageBarFill');
        const covTotal = document.getElementById('covTotal');
        const covCovered = document.getElementById('covCovered');
        const covPct = document.getElementById('covPct');
        const noMissingReqs = document.getElementById('noMissingReqs');
        const missingReqsList = document.getElementById('missingReqsList');

        const pct = coverage.coverage_pct ?? 0;
        covPctBadge.textContent = `${pct}%`;
        if (pct === 100) {
            covPctBadge.className = 'header-badge pass';
        } else {
            covPctBadge.className = 'header-badge fail';
        }

        covBarFill.style.width = `${pct}%`;
        covTotal.textContent = coverage.requirements ?? 0;
        covCovered.textContent = coverage.covered ?? 0;
        covPct.textContent = `${pct}%`;

        missingReqsList.innerHTML = '';
        const missing = coverage.missing || [];
        if (missing.length === 0) {
            noMissingReqs.classList.remove('hidden');
            missingReqsList.classList.add('hidden');
        } else {
            noMissingReqs.classList.add('hidden');
            missingReqsList.classList.remove('hidden');
            missing.forEach(req => {
                const li = document.createElement('li');
                li.textContent = req;
                missingReqsList.appendChild(li);
            });
        }
    }

    function renderExecution(execution) {
        const execBadge = document.getElementById('executionBadge');
        const execSuccess = document.getElementById('executionSuccessBox');
        const execFail = document.getElementById('executionFailBox');
        const execErrorsList = document.getElementById('executionErrorsList');

        execErrorsList.innerHTML = '';
        const execStatus = execution.status || 'FAIL';
        execBadge.textContent = execStatus;
        if (execStatus === 'PASS') {
            execBadge.className = 'header-badge pass';
            execSuccess.classList.remove('hidden');
            execFail.classList.add('hidden');
            execErrorsList.classList.add('hidden');
        } else {
            execBadge.className = 'header-badge fail';
            execSuccess.classList.add('hidden');
            execFail.classList.remove('hidden');
            execErrorsList.classList.remove('hidden');

            const errors = execution.errors || [];
            errors.forEach(err => {
                const li = document.createElement('li');
                li.textContent = err;
                execErrorsList.appendChild(li);
            });
        }
    }

    function renderCompileReport(compile_report) {
        document.getElementById('compileReportCode').textContent = JSON.stringify(compile_report, null, 2);
    }

    function renderMetrics(metrics, validation, repairs, coverage) {
        // Upper metrics cards
        const latCard = document.getElementById('metricLatency');
        const valCard = document.getElementById('metricValidation');
        const repCard = document.getElementById('metricRepairs');
        const covCard = document.getElementById('metricCoverage');

        latCard.textContent = `${metrics.latency_ms || 0} ms`;

        if (validation.length === 0) {
            valCard.textContent = 'PASS';
            valCard.className = 'metric-value success';
        } else {
            valCard.textContent = `${validation.length} ERR`;
            valCard.className = 'metric-value error';
        }

        repCard.textContent = repairs.length;
        if (repairs.length > 0) {
            repCard.className = 'metric-value warning';
        } else {
            repCard.className = 'metric-value';
        }

        const covPct = coverage.coverage_pct ?? 0;
        covCard.textContent = `${covPct}%`;
        if (covPct === 100) {
            covCard.className = 'metric-value success';
        } else if (covPct > 70) {
            covCard.className = 'metric-value warning';
        } else {
            covCard.className = 'metric-value error';
        }

        // Detailed bottom metrics table
        document.getElementById('metricTableLatency').textContent = `${metrics.latency_ms || 0} ms`;
        document.getElementById('metricTableAiCalls').textContent = metrics.ai_calls ?? 0;
        document.getElementById('metricTableInputTokens').textContent = metrics.input_tokens ?? 0;
        document.getElementById('metricTableOutputTokens').textContent = metrics.output_tokens ?? 0;
        document.getElementById('metricTableCost').textContent = `$${(metrics.est_cost_usd ?? 0).toFixed(6)}`;
        document.getElementById('metricTableRetries').textContent = metrics.retries ?? 0;
    }
});
