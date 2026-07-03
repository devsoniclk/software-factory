import { useState, useEffect, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { Plus, ArrowUpRight, CheckCircle2, GitBranch, Sparkles, GitCommit, Trash2, X, MoreHorizontal, Terminal, Copy, Check, Flag, ClipboardList } from 'lucide-react';
import Modal from '../components/Modal';
import ProductInterviewModal from '../components/ProductInterviewModal';
import {
  useProjects, useCreateProject, useDeleteProject, useRequirements, useBlueprints,
  useFeedback, useGitExport, usePendingWorkOrders, useProjectFlags, useMcpInfo,
} from '../api/hooks';

function Toast({ message, type = 'success', onDismiss }) {
  useEffect(() => {
    const t = setTimeout(onDismiss, 4000);
    return () => clearTimeout(t);
  }, [onDismiss]);
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: 20 }}
      style={{
        position: 'fixed', bottom: 24, right: 24, zIndex: 1000,
        display: 'flex', alignItems: 'center', gap: 10,
        padding: '12px 16px', borderRadius: 10,
        background: type === 'error' ? '#FEE2E2' : '#DCFCE7',
        border: `1px solid ${type === 'error' ? '#FECACA' : '#BBF7D0'}`,
        color: type === 'error' ? '#991B1B' : '#166534',
        fontSize: 13, fontWeight: 500, boxShadow: 'var(--shadow-lg)',
        maxWidth: 380,
      }}
    >
      <span style={{ flex: 1 }}>{message}</span>
      <button onClick={onDismiss} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 2, color: 'inherit', opacity: 0.6, display: 'flex' }}>
        <X size={14} />
      </button>
    </motion.div>
  );
}

const stagger = (i) => ({ initial: { opacity: 0, y: 8 }, animate: { opacity: 1, y: 0 }, transition: { duration: 0.22, delay: i * 0.05, ease: [0.4, 0, 0.2, 1] } });

const STATUS_STYLE = {
  pending:     { bg: 'rgba(255,159,10,0.10)',  color: '#B97000', border: 'rgba(255,159,10,0.22)'  },
  in_progress: { bg: 'rgba(0,82,255,0.08)',    color: '#0042CC', border: 'rgba(0,82,255,0.18)'   },
  in_review:   { bg: 'rgba(139,92,246,0.09)',  color: '#6D28D9', border: 'rgba(139,92,246,0.20)' },
  completed:   { bg: 'rgba(40,205,65,0.08)',   color: '#15803D', border: 'rgba(40,205,65,0.20)'  },
  done:        { bg: 'rgba(40,205,65,0.08)',   color: '#15803D', border: 'rgba(40,205,65,0.20)'  },
  active:      { bg: 'rgba(40,205,65,0.08)',   color: '#15803D', border: 'rgba(40,205,65,0.20)'  },
  draft:       { bg: 'rgba(0,0,0,0.05)',       color: '#555',    border: 'rgba(0,0,0,0.10)'      },
};

function StatusPill({ status }) {
  const s = (status || 'draft').toLowerCase().replace(/ /g, '_');
  const style = STATUS_STYLE[s] || STATUS_STYLE.draft;
  const label = (status || 'Draft').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
  return (
    <span style={{
      padding: '2px 9px', fontSize: 11, fontWeight: 500, borderRadius: 999,
      background: style.bg, color: style.color, border: `1px solid ${style.border}`,
      whiteSpace: 'nowrap', letterSpacing: '0.01em',
    }}>{label}</span>
  );
}

function StatCard({ label, value, sub, to, delay }) {
  const navigate = useNavigate();
  return (
    <motion.div {...stagger(delay)}
      onClick={() => navigate(to)}
      style={{
        background: 'var(--color-bg)', border: '1px solid var(--border)',
        borderRadius: 10, padding: '14px 16px',
        cursor: 'pointer', position: 'relative', overflow: 'hidden',
        transition: 'box-shadow 0.15s, border-color 0.15s',
      }}
      onMouseEnter={(e) => { e.currentTarget.style.boxShadow = 'var(--shadow-sm)'; e.currentTarget.style.borderColor = 'var(--border-emphasized)'; }}
      onMouseLeave={(e) => { e.currentTarget.style.boxShadow = 'none'; e.currentTarget.style.borderColor = 'var(--border)'; }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
        <span style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-tertiary)' }}>{label}</span>
        <ArrowUpRight size={12} strokeWidth={1.5} style={{ color: 'var(--text-tertiary)' }} />
      </div>
      <div style={{ fontSize: 22, fontWeight: 700, color: 'var(--text-primary)', letterSpacing: '-0.5px', lineHeight: 1 }}>{value ?? 0}</div>
      {sub && <div style={{ fontSize: 11, color: 'var(--text-tertiary)', marginTop: 4 }}>{sub}</div>}
    </motion.div>
  );
}

function McpCallout({ delay }) {
  const { data: mcp } = useMcpInfo();
  const [copied, setCopied] = useState(false);

  const prompt = mcp
    ? `Install the skill so your coding agent can operate Software Factory headlessly. Write Requirements, read Blueprints, and execute Work Orders with your agent.\n\nMCP endpoint: ${mcp.connect?.claude_code || 'claude mcp add studio-1024 --transport http --url http://localhost:8099/mcp'}\nTools available: ${(mcp.tools || []).join(', ')}`
    : '';

  const handleCopy = () => {
    navigator.clipboard.writeText(prompt);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <motion.div {...stagger(delay)} style={{
      background: 'var(--color-bg)', border: '1px solid var(--border)',
      borderRadius: 12, padding: '16px 18px', marginBottom: 16,
      display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 16, flexWrap: 'wrap',
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, minWidth: 0 }}>
        <div style={{ width: 34, height: 34, borderRadius: 8, background: 'var(--accent-bg)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
          <Terminal size={16} strokeWidth={1.5} style={{ color: 'var(--accent)' }} />
        </div>
        <div style={{ minWidth: 0 }}>
          <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-primary)' }}>Bring Software Factory into Your Coding Agent</div>
          <div style={{ fontSize: 12, color: 'var(--text-tertiary)', marginTop: 2 }}>Install the skill so your coding agent can operate Software Factory headlessly.</div>
        </div>
      </div>
      <div style={{ display: 'flex', gap: 8, flexShrink: 0 }}>
        <button onClick={handleCopy} disabled={!mcp} className="btn-ghost" style={{ fontSize: 12, gap: 6 }}>
          {copied ? <Check size={13} strokeWidth={1.5} /> : <Copy size={13} strokeWidth={1.5} />} {copied ? 'Copied' : 'Copy Prompt'}
        </button>
        <a
          href="https://factory.8090.ai/docs/mcp"
          onClick={(e) => e.preventDefault()}
          className="btn-primary"
          style={{ fontSize: 12, textDecoration: 'none' }}
          title={mcp?.connect?.claude_code || 'Connect via MCP'}
        >
          Get Skill
        </a>
      </div>
    </motion.div>
  );
}

function PendingWorkOrdersPanel({ projectId, delay }) {
  const { data: pending, isLoading } = usePendingWorkOrders(projectId);
  const list = Array.isArray(pending) ? pending : [];

  return (
    <motion.div {...stagger(delay)} style={{ marginBottom: 16 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
        <div>
          <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-primary)' }}>Pending Work Orders</div>
          <div style={{ fontSize: 12, color: 'var(--text-tertiary)', marginTop: 2 }}>Active tickets that need attention across all phases</div>
        </div>
        {list.length > 0 && (
          <Link to={`/project/${projectId}/work-orders`} style={{ fontSize: 12, color: 'var(--accent)', textDecoration: 'none', fontWeight: 500 }}>View all</Link>
        )}
      </div>
      <div style={{ background: 'var(--color-bg)', border: '1px solid var(--border)', borderRadius: 12, overflow: 'hidden' }}>
        {isLoading ? (
          <div className="skeleton" style={{ height: 72 }} />
        ) : list.length === 0 ? (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', padding: '28px 16px', gap: 8 }}>
            <ClipboardList size={20} strokeWidth={1.5} style={{ color: 'var(--text-tertiary)' }} />
            <span style={{ fontSize: 13, color: 'var(--text-tertiary)' }}>No Pending Work Orders</span>
            <Link to={`/project/${projectId}/work-orders`} style={{ fontSize: 12, color: 'var(--accent)', textDecoration: 'none' }}>Go to Work Orders</Link>
          </div>
        ) : (
          list.slice(0, 5).map((wo, i) => (
            <div
              key={wo.id}
              style={{
                display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                padding: '13px 18px',
                borderBottom: i < Math.min(list.length, 5) - 1 ? '1px solid var(--border)' : 'none',
                gap: 12,
              }}
            >
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 500, color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{wo.title}</div>
                {wo.description && (
                  <div style={{ fontSize: 12, color: 'var(--text-tertiary)', marginTop: 2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{wo.description}</div>
                )}
              </div>
              <StatusPill status={wo.status || 'pending'} />
            </div>
          ))
        )}
      </div>
    </motion.div>
  );
}

function FlaggedCommentsPanel({ projectId, delay }) {
  const { data: flags, isLoading } = useProjectFlags(projectId);
  const list = Array.isArray(flags) ? flags : [];

  return (
    <motion.div {...stagger(delay)}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 10 }}>
        <Flag size={13} strokeWidth={1.5} style={{ color: 'var(--status-error)' }} />
        <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-primary)' }}>Flagged Comments</div>
      </div>
      <div style={{ fontSize: 12, color: 'var(--text-tertiary)', marginTop: -6, marginBottom: 10 }}>Open comments flagged for attention across all modules</div>
      <div style={{ background: 'var(--color-bg)', border: '1px solid var(--border)', borderRadius: 12, overflow: 'hidden' }}>
        {isLoading ? (
          <div className="skeleton" style={{ height: 72 }} />
        ) : list.length === 0 ? (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', padding: '28px 16px', gap: 8 }}>
            <Flag size={20} strokeWidth={1.5} style={{ color: 'var(--text-tertiary)' }} />
            <span style={{ fontSize: 13, color: 'var(--text-tertiary)' }}>No flagged comments</span>
          </div>
        ) : (
          list.slice(0, 5).map((f, i) => (
            <div
              key={f.id}
              style={{
                display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                padding: '13px 18px',
                borderBottom: i < Math.min(list.length, 5) - 1 ? '1px solid var(--border)' : 'none',
                gap: 12,
              }}
            >
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 500, color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{f.reason || 'Flagged for review'}</div>
                <div style={{ fontSize: 12, color: 'var(--text-tertiary)', marginTop: 2 }}>{f.entity_type} · {f.entity_id?.slice(0, 10)}</div>
              </div>
              <StatusPill status={f.flag_type || 'review'} />
            </div>
          ))
        )}
      </div>
    </motion.div>
  );
}

function ProjectRow({ project: p, onInterview, onGitExport, onDelete }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef(null);
  const pid = p.id || p.project_id;

  useEffect(() => {
    const handler = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) setMenuOpen(false);
    };
    if (menuOpen) document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, [menuOpen]);

  return (
    <div style={{ position: 'relative' }}>
      <Link
        to={`/project/${pid}/requirements`}
        style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          padding: '14px 16px',
          background: 'var(--color-bg)', border: '1px solid var(--border)',
          borderRadius: 12, textDecoration: 'none',
          transition: 'box-shadow 0.15s, border-color 0.15s',
          gap: 12,
        }}
        onMouseEnter={(e) => { e.currentTarget.style.boxShadow = 'var(--shadow-sm)'; e.currentTarget.style.borderColor = 'var(--border-emphasized)'; }}
        onMouseLeave={(e) => { e.currentTarget.style.boxShadow = 'none'; e.currentTarget.style.borderColor = 'var(--border)'; }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
          <div style={{ width: 28, height: 28, borderRadius: 7, background: 'var(--accent)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
            <span style={{ fontSize: 11, fontWeight: 800, color: '#fff' }}>{(p.name || 'P')[0].toUpperCase()}</span>
          </div>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.name}</div>
            {p.description && (
              <div style={{ fontSize: 12, color: 'var(--text-tertiary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', marginTop: 1 }}>{p.description}</div>
            )}
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
          {p.created_at && (
            <span style={{ fontSize: 12, color: 'var(--text-tertiary)', display: 'none' }} className="proj-date">
              {new Date(p.created_at).toLocaleDateString()}
            </span>
          )}
          <StatusPill status="active" />
          <button
            onClick={(e) => { e.preventDefault(); onInterview(); }}
            className="btn-ai"
            style={{ fontSize: 11, padding: '3px 9px', gap: 4 }}
          >
            <Sparkles size={10} strokeWidth={1.5} /> Overview
          </button>
          <button
            onClick={(e) => { e.preventDefault(); setMenuOpen((o) => !o); }}
            style={{
              width: 28, height: 28, display: 'flex', alignItems: 'center', justifyContent: 'center',
              background: 'none', border: '1px solid var(--border)', borderRadius: 7,
              cursor: 'pointer', color: 'var(--text-secondary)',
              transition: 'border-color 0.1s, background 0.1s',
            }}
            onMouseEnter={(e) => { e.currentTarget.style.background = 'var(--color-bg-hover)'; }}
            onMouseLeave={(e) => { e.currentTarget.style.background = 'none'; }}
            aria-label="More actions"
          >
            <MoreHorizontal size={13} strokeWidth={1.5} />
          </button>
        </div>
      </Link>

      {/* Overflow menu */}
      <AnimatePresence>
        {menuOpen && (
          <motion.div
            ref={menuRef}
            initial={{ opacity: 0, scale: 0.96, y: -4 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: -4 }}
            transition={{ duration: 0.1 }}
            style={{
              position: 'absolute', right: 0, top: 'calc(100% + 4px)',
              background: 'var(--color-bg)', border: '1px solid var(--border)',
              borderRadius: 10, boxShadow: 'var(--shadow-md)',
              zIndex: 50, minWidth: 160, overflow: 'hidden',
            }}
          >
            {[
              { icon: GitCommit, label: 'Git Export', action: onGitExport, color: 'var(--text-primary)' },
              { icon: Trash2, label: 'Delete Project', action: onDelete, color: 'var(--status-error)' },
            ].map(({ icon: Icon, label, action, color }) => (
              <button
                key={label}
                onClick={(e) => { e.preventDefault(); setMenuOpen(false); action(); }}
                style={{
                  display: 'flex', alignItems: 'center', gap: 8,
                  width: '100%', padding: '10px 14px',
                  background: 'none', border: 'none', cursor: 'pointer',
                  fontFamily: 'inherit', fontSize: 13, color, textAlign: 'left',
                  transition: 'background 0.1s',
                }}
                onMouseEnter={(e) => { e.currentTarget.style.background = 'var(--color-bg-secondary)'; }}
                onMouseLeave={(e) => { e.currentTarget.style.background = 'none'; }}
              >
                <Icon size={13} strokeWidth={1.5} />
                {label}
              </button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export default function Dashboard() {
  const [createOpen, setCreateOpen] = useState(false);
  const [interviewProjectId, setInterviewProjectId] = useState(null);
  const [name, setName] = useState('');
  const [desc, setDesc] = useState('');

  const { data: projects, isLoading: projectsLoading } = useProjects();
  const createProject = useCreateProject();
  const deleteProject = useDeleteProject();
  const gitExport = useGitExport();
  const [toasts, setToasts] = useState([]);
  const [exportMsg, setExportMsg] = useState({});

  const addToast = (message, type = 'success') => {
    const id = Date.now();
    setToasts((t) => [...t, { id, message, type }]);
  };
  const dismissToast = (id) => setToasts((t) => t.filter((x) => x.id !== id));
  const projectList = Array.isArray(projects) ? projects : projects?.items || projects?.projects || [];

  // Metrics reflect the first project (sidebar-selected project drives project-scoped pages)
  const firstProject = projectList[0];
  const pid = firstProject?.id || firstProject?.project_id;
  const { data: reqs }       = useRequirements(pid);
  const { data: blueprints } = useBlueprints(pid);
  const { data: feedback }   = useFeedback(pid);
  const { data: pendingWoData } = usePendingWorkOrders(pid);

  const reqList  = Array.isArray(reqs)       ? reqs       : reqs?.requirements       || reqs?.items       || [];
  const bpList   = Array.isArray(blueprints)  ? blueprints  : blueprints?.blueprints  || blueprints?.items  || [];
  const fbList   = Array.isArray(feedback)    ? feedback    : feedback?.feedback      || feedback?.items    || [];
  const pendingWo = Array.isArray(pendingWoData) ? pendingWoData : [];

  const handleCreate = () => {
    if (!name.trim()) return;
    createProject.mutate({ name, description: desc }, {
      onSuccess: (created) => {
        setCreateOpen(false);
        setName('');
        setDesc('');
        // Launch product interview for the new project
        setInterviewProjectId(created.id);
      },
    });
  };

  return (
    <div style={{ padding: 'var(--page-padding)', maxWidth: 1100, margin: '0 auto' }}>
      <AnimatePresence>
        {toasts.map((t) => <Toast key={t.id} message={t.message} type={t.type} onDismiss={() => dismissToast(t.id)} />)}
      </AnimatePresence>

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: 32 }}>
        <motion.div {...stagger(0)}>
          <h1 style={{ fontSize: 26, fontWeight: 800, color: 'var(--text-primary)', letterSpacing: '-0.6px', lineHeight: 1.1 }}>
            {firstProject?.name || 'Software Factory'}
          </h1>
          <p style={{ fontSize: 13, color: 'var(--text-secondary)', marginTop: 4 }}>
            Track your progress across all modules
          </p>
        </motion.div>
        <motion.div {...stagger(1)}>
          <button onClick={() => setCreateOpen(true)} className="btn-primary">
            <Plus size={14} strokeWidth={2} /> New Project
          </button>
        </motion.div>
      </div>

      {/* Stat cards — compact, matches reference density */}
      <div className="stat-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 10, marginBottom: 16 }}>
        <StatCard label="Requirements" value={reqList.length || 0}  sub="Feature nodes"      to={pid ? `/project/${pid}/requirements` : '/requirements'} delay={2} />
        <StatCard label="Blueprints"   value={bpList.length || 0}   sub="Blueprints created" to={pid ? `/project/${pid}/blueprints`   : '/blueprints'}   delay={3} />
        <StatCard label="Work Orders"  value={pendingWo.length}     sub="Phases pending"     to={pid ? `/project/${pid}/work-orders`  : '/work-orders'}  delay={4} />
        <StatCard label="Feedback"     value={fbList.length || 0}   sub="Feedback items"     to={pid ? `/project/${pid}/feedback`     : '/feedback'}     delay={5} />
      </div>

      {/* MCP / coding agent integration callout */}
      {pid && <McpCallout delay={6} />}

      {/* Pending work orders + flagged comments — project-wide aggregation */}
      {pid && (
        <>
          <PendingWorkOrdersPanel projectId={pid} delay={7} />
          <FlaggedCommentsPanel projectId={pid} delay={8} />
        </>
      )}

      {/* Projects list */}
      {projectList.length > 0 && (
        <motion.div {...stagger(9)} style={{ marginTop: 24, marginBottom: 24 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
            <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-tertiary)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Projects</span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            {projectList.map((p) => (
              <ProjectRow
                key={p.id || p.project_id}
                project={p}
                onInterview={() => setInterviewProjectId(p.id || p.project_id)}
                onGitExport={() => {
                  const pid = p.id || p.project_id;
                  gitExport.mutate(pid, {
                    onSuccess: (d) => addToast(`Exported to ${d.path}`, 'success'),
                    onError: () => addToast('Git export failed — check backend logs', 'error'),
                  });
                }}
                onDelete={() => {
                  if (window.confirm(`Delete "${p.name}"?\n\nThis permanently deletes all requirements, blueprints, work orders, tests and feedback. This cannot be undone.`)) {
                    deleteProject.mutate(p.id || p.project_id, {
                      onError: () => addToast('Failed to delete project', 'error'),
                    });
                  }
                }}
              />
            ))}
          </div>
        </motion.div>
      )}

      {/* Empty state when no projects */}
      {!projectsLoading && projectList.length === 0 && (
        <motion.div {...stagger(2)} style={{ textAlign: 'center', padding: '60px 0' }}>
          <div style={{ width: 48, height: 48, borderRadius: 12, background: 'var(--color-bg)', border: '1px solid var(--border)', display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto 16px' }}>
            <CheckCircle2 size={20} strokeWidth={1.5} style={{ color: 'var(--text-tertiary)' }} />
          </div>
          <div style={{ fontSize: 15, fontWeight: 600, color: 'var(--text-primary)', marginBottom: 6 }}>No projects yet</div>
          <div style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 20 }}>Create your first project to get started.</div>
          <button onClick={() => setCreateOpen(true)} className="btn-primary">
            <Plus size={14} strokeWidth={2} /> Create Project
          </button>
        </motion.div>
      )}

      <ProductInterviewModal
        projectId={interviewProjectId}
        isOpen={!!interviewProjectId}
        onClose={() => setInterviewProjectId(null)}
      />

      <Modal isOpen={createOpen} onClose={() => setCreateOpen(false)} title="New Project">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div>
            <label style={{ display: 'block', fontSize: 13, color: 'var(--text-secondary)', marginBottom: 6, fontWeight: 500 }}>Name</label>
            <input value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && handleCreate()} placeholder="My Project" className="input-base" />
          </div>
          <div>
            <label style={{ display: 'block', fontSize: 13, color: 'var(--text-secondary)', marginBottom: 6, fontWeight: 500 }}>Description</label>
            <textarea value={desc} onChange={(e) => setDesc(e.target.value)} rows={3} placeholder="What are you building?" className="input-base" style={{ resize: 'none' }} />
          </div>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, paddingTop: 4 }}>
            <button onClick={() => setCreateOpen(false)} className="btn-ghost">Cancel</button>
            <button onClick={handleCreate} disabled={!name.trim() || createProject.isPending} className="btn-primary">
              {createProject.isPending ? 'Creating…' : 'Create Project'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
