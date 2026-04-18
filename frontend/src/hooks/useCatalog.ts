import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/client";

export function useReceivableTypes() {
  return useQuery({
    queryKey: ["catalog", "receivable-types"],
    queryFn: () => api.receivableTypes(),
  });
}

export function useAssignors() {
  return useQuery({
    queryKey: ["catalog", "assignors"],
    queryFn: () => api.assignors(),
  });
}
