return {
  {
    "github/copilot.vim",
    event = "VeryLazy",
    version = "*",
    init = function()
      -- 자동 제안 끔. 아래 키를 누를 때만 제안 요청
      vim.g.copilot_enabled = false
    end,
    keys = {
      -- Ghostty 는 Option 을 Alt 로 보내지 않아 기본 키(<M-\>)가 닿지 않으므로 Ctrl-l 사용
      { "<C-l>", "<Plug>(copilot-suggest)", mode = "i", remap = true, desc = "Copilot 제안 요청" },
    },
    -- keymap.set('i', '<C-J>', 'copilot#Accept("\\<CR>")', {
    --   expr = true,
    --   replace_keycodes = false
    -- }),
    -- g.copilot_no_tab_map = true,
    -- :imap
    -- i  <M-Right>     <Plug>(copilot-accept-word)
    -- i  <M-C-Right>   <Plug>(copilot-accept-line)
    -- i  <M-Bslash>    <Plug>(copilot-suggest)
    -- i  <M-[>         <Plug>(copilot-previous)
    -- i  <M-]>         <Plug>(copilot-next)
  },
}
