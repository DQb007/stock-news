import { ChevronLeft, ChevronRight, RefreshCw, Search } from "lucide-react";
import { SelectControl } from "./SelectControl";

export interface FilterOption {
  label: string;
  value: string;
}

interface FilterBarProps {
  searchLabel?: string;
  searchValue?: string;
  onSearchChange?: (value: string) => void;
  filterLabel?: string;
  filterValue?: string;
  filterOptions?: FilterOption[];
  onFilterChange?: (value: string) => void;
  page?: number;
  limit?: number;
  rowCount?: number;
  onPageChange?: (page: number) => void;
  onRefresh?: () => void;
}

interface PaginationBarProps {
  page: number;
  limit: number;
  rowCount: number;
  totalCount?: number;
  onPageChange: (page: number) => void;
  onRefresh: () => void;
  canNextPage?: boolean;
  pageSizeOptions?: number[];
  onLimitChange?: (limit: number) => void;
}

export function FilterBar({
  searchLabel = "搜索",
  searchValue = "",
  onSearchChange,
  filterLabel = "筛选",
  filterValue = "",
  filterOptions = [],
  onFilterChange
}: FilterBarProps) {
  return (
    <div className="filter-bar">
      {onSearchChange ? (
        <label className="filter-control filter-control--search">
          <span>{searchLabel}</span>
          <div className="filter-input-shell">
            <Search size={16} />
            <input
              value={searchValue}
              onChange={(event) => onSearchChange(event.target.value)}
              placeholder="输入关键字"
            />
          </div>
        </label>
      ) : null}
      {filterOptions.length > 0 && onFilterChange ? (
        <div className="filter-control">
          <span>{filterLabel}</span>
          <SelectControl value={filterValue} options={filterOptions} onChange={onFilterChange} />
        </div>
      ) : null}
    </div>
  );
}

export function PaginationBar({
  page,
  limit,
  rowCount,
  totalCount,
  onPageChange,
  onRefresh,
  canNextPage,
  pageSizeOptions = [10, 20, 50, 100, 200],
  onLimitChange
}: PaginationBarProps) {
  const canPrev = page > 0;
  const canNext = canNextPage ?? rowCount >= limit;
  const start = rowCount === 0 ? 0 : page * limit + 1;
  const end = page * limit + rowCount;
  const totalResultLabel =
    typeof totalCount === "number" ? (
      <>
        ，共 <strong>{totalCount}</strong> 条结果
      </>
    ) : null;

  return (
    <div className="pagination-bar">
      <div className="pagination-summary">
        <span>
          显示 <strong>{start}</strong> 至 <strong>{end}</strong> 条{totalResultLabel}
        </span>
        <label className="page-size-select">
          <span>每页</span>
          <SelectControl
            value={String(limit)}
            options={pageSizeOptions.map((option) => ({
              label: String(option),
              value: String(option)
            }))}
            onChange={(nextValue) => {
              onPageChange(0);
              onLimitChange?.(Number(nextValue));
            }}
            disabled={!onLimitChange}
            ariaLabel="选择每页数量"
            placement="top"
          />
        </label>
      </div>
      <div className="pagination-actions">
        <button className="ghost-button" type="button" onClick={onRefresh} title="刷新">
          <RefreshCw size={16} />
        </button>
        <button
          className="ghost-button"
          type="button"
          disabled={!canPrev}
          onClick={() => onPageChange(page - 1)}
          title="上一页"
        >
          <ChevronLeft size={16} />
        </button>
        <span className="page-indicator">{page + 1}</span>
        <button
          className="ghost-button"
          type="button"
          disabled={!canNext}
          onClick={() => onPageChange(page + 1)}
          title="下一页"
        >
          <ChevronRight size={16} />
        </button>
      </div>
    </div>
  );
}
