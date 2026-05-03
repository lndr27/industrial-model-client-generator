// Minimal engine type stubs for LSP validation of generated code

export type NodeId = { space: string; externalId: string }

export type SortDirection = 'asc' | 'desc'

export type StringFilters = { eq?: string; in?: string[]; prefix?: string }
export type NumberFilters = { eq?: number; gt?: number; gte?: number; lt?: number; lte?: number }
export type BooleanFilters = { eq?: boolean }
export type DateFilters = { eq?: string; gt?: string; gte?: string; lt?: string; lte?: string }
export type NodeIdFilters = { eq?: NodeId; in?: NodeId[] }
export type ListFilters = { containsAny?: unknown[]; containsAll?: unknown[] }

export type Paginated<T> = { items: T[]; nextCursor?: string }

export type GetPayload<
  TBase,
  TRelations,
  TInclude extends Record<string, boolean> = {},
> = TBase & {
  [K in keyof TInclude & keyof TRelations as TInclude[K] extends true ? K : never]: TRelations[K]
}

export declare class Engine {
  query(view: string, params?: unknown): Promise<Paginated<Record<string, unknown>>>
}
