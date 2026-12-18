-- Claude Code CLI 와 nvim 연동 (/ide 로 연결, 선택 영역 전달, diff 수락/거절)
-- NOTE: <leader>a 는 keymaps.lua 에서 전체 선택으로 쓰므로 접두어를 <leader>A 로 둔다
return {
  {
    "coder/claudecode.nvim",
    dependencies = { "folke/snacks.nvim" },
    config = true,
    keys = {
      -- 그룹 이름용. nil 이면 첫 로드 때 Space A 가 기본 동작(A = 줄 끝 입력)으로 샌다
      { "<leader>A", "", desc = "+Claude Code" },
      { "<leader>Ac", "<cmd>ClaudeCode<cr>", desc = "Toggle Claude" },
      { "<leader>Af", "<cmd>ClaudeCodeFocus<cr>", desc = "Focus Claude" },
      { "<leader>Ar", "<cmd>ClaudeCode --resume<cr>", desc = "Resume Claude" },
      { "<leader>AC", "<cmd>ClaudeCode --continue<cr>", desc = "Continue Claude" },
      { "<leader>Ab", "<cmd>ClaudeCodeAdd %<cr>", desc = "Add current buffer" },
      { "<leader>As", "<cmd>ClaudeCodeSend<cr>", mode = "v", desc = "Send selection to Claude" },
      { "<leader>Aa", "<cmd>ClaudeCodeDiffAccept<cr>", desc = "Accept diff" },
      { "<leader>Ad", "<cmd>ClaudeCodeDiffDeny<cr>", desc = "Deny diff" },
    },
  },
}
