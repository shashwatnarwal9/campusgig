import { request } from './apiClient';
import type { PlatformStats } from '../types/admin';

export const statsApi = {
  platform: (signal?: AbortSignal) => request<PlatformStats>('/api/v1/stats', { signal }),
};
