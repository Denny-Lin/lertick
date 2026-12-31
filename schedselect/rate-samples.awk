NF != 7 || $1 !~ /^[0-9]+$/ || $1 >= 16 || $2 !~ /^[0-9]+$/ ||
    $3 !~ /^[0-9]+$/ || $4 !~ /^0$/ || $5 !~ /^[0-9]+$/ ||
    $6 !~ /^[0-9]+$/ || $6 >= 1000000 || $7 !~ /^[0-9]+$/ || $7 > $3 {
    bad = 1
    next
}
{
    seen[$1 + 0] = 1
    print $3
    print $7 > lag_output
}
END {
    for (client = 0; client < 16; client++)
        if (!(client in seen))
            bad = 1
    exit bad + 0
}
