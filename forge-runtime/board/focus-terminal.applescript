-- Focus an existing interactive session. Never type a response on the user's behalf.
on run argv
    set targetTTY to item 1 of argv
    if application "Terminal" is not running then return "missing"
    tell application "Terminal"
        repeat with win in windows
            repeat with tabRef in tabs of win
                if tty of tabRef is targetTTY then
                    set selected tab of win to tabRef
                    set miniaturized of win to false
                    set index of win to 1
                    activate
                    return "focused"
                end if
            end repeat
        end repeat
    end tell
    return "missing"
end run
