import { request } from './apiClient';
import type { ReputationSummary } from '../types/reputation';

export const userApi = {
  reputation: (userId: string, signal?: AbortSignal) =>
    request<ReputationSummary>(`/api/v1/users/${userId}/reputation`, { signal }),
};
