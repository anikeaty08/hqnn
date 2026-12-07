'use client';

import { Password } from '../account/Password';
import { DeleteAccount } from '../account/DeleteAccount';
import { Profile } from '../account/Profile';
import { Sessions } from '../account/Sessions';
import { ApiKeys } from '../keys/ApiKeys';
import { MemoryPanel } from '../MemoryPanel';
import { NotificationsPanel } from '../NotificationsPanel';
import { UsagePanel } from '../UsagePanel';
import { Members } from '../../project/Members';
import { ActivityLog } from '../project/ActivityLog';
import { DataExport } from '../project/DataExport';
import { DeleteProject } from '../project/DeleteProject';
import { General } from '../project/General';
import { ModelChoice } from '../project/ModelChoice';
import { Sharing } from '../project/Sharing';

export const ACCOUNT = [
  { id: 'profile', label: 'Profile', render: () => <Profile /> },
  { id: 'security', label: 'Security', render: () => <div className="space-y-6"><Password /><Sessions /></div> },
  { id: 'keys', label: 'API keys', render: () => <ApiKeys /> },
  { id: 'ai', label: 'AI and memory', render: () => <MemoryPanel /> },
  { id: 'usage', label: 'Usage', render: () => <UsagePanel /> },
  { id: 'notifications', label: 'Notifications', render: () => <NotificationsPanel /> },
  { id: 'delete-account', label: 'Delete account', render: () => <DeleteAccount /> },
];

export const PROJECT = [
  { id: 'general', label: 'General', render: (p) => <General {...p} /> },
  { id: 'members', label: 'Members and roles', render: ({ project }) => <Members projectId={project.id} role={project.role} /> },
  { id: 'sharing', label: 'Sharing links', render: (p) => <Sharing {...p} /> },
  { id: 'models', label: 'Models', render: (p) => <ModelChoice {...p} /> },
  { id: 'data', label: 'Data and export', render: (p) => <DataExport {...p} /> },
  { id: 'activity', label: 'Activity log', render: (p) => <ActivityLog {...p} /> },
  { id: 'delete-project', label: 'Delete project', render: (p) => <DeleteProject {...p} /> },
];
