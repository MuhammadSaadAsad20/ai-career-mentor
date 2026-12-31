/** Server data in the page, shared between components and kept up to date. */

import { QueryCache, QueryClient, MutationCache, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type Account, ApiError, type Filters, type Interview, api } from "./api";
import { clearDrafts } from "./drafts";

export function createQueryClient(): QueryClient {
  // The session can end at any time, for example after a password reset on another device.
  const onError = (error: Error) => {
    if (error instanceof ApiError && error.code === "not_logged_in") client.setQueryData(["account"], null);
  };
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        retry: (count, error) => count < 2 && error instanceof ApiError && ["network", "unknown"].includes(error.code),
      },
    },
  });
  return client;
}

export const useAccount = () => useQuery({ queryKey: ["account"], queryFn: api.account });

export const useSite = () => useQuery({ queryKey: ["site"], queryFn: api.site, staleTime: Infinity });

export const PAGE_SIZE = 20;
export const useInterviews = (page: number, filters: Filters) =>
  useQuery({
    queryKey: ["interviews", "list", page, filters],
    queryFn: () => api.interviews(PAGE_SIZE, (page - 1) * PAGE_SIZE, filters),
    // While a filter changes, keep showing the last list instead of an empty page.
    placeholderData: (previous) => previous,
  });

export const useProgress = () => useQuery({ queryKey: ["interviews", "progress"], queryFn: api.progress });

export const useInterview = (id: number) =>
  useQuery({
    queryKey: ["interview", id],
    queryFn: () => api.interview(id),
    // An evaluation that was running when the page was reloaded finishes on its own.
    refetchInterval: ({ state }) =>
      state.data?.questions.some((question) => question.status === "pending_evaluation") ? 10_000 : false,
  });

/** For changes that return the updated interview. */
export function useInterviewChange<Input>(change: (input: Input) => Promise<Interview>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSuccess: (interview) => {
      client.setQueryData(["interview", interview.id], interview);
      return client.invalidateQueries({ queryKey: ["interviews"] });
    },
  });
}

export function useDeleteInterview() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.deleteInterview,
    onSuccess: () => client.invalidateQueries({ queryKey: ["interviews"] }),
  });
}

/** After a login or a password change. Drops what the page still holds for whoever used it before. */
export function useSetAccount() {
  const client = useQueryClient();
  return (account: Account | null) => {
    client.removeQueries({ predicate: (query) => query.queryKey[0] !== "account" });
    client.setQueryData(["account"], account);
  };
}

/** After somebody chose to leave. */
export function useForgetAccount() {
  const setAccount = useSetAccount();
  return () => {
    clearDrafts();
    setAccount(null);
  };
}
