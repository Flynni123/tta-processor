create_clock -name clk50 -period 20.000 [get_ports MAX10_CLK1_50]
derive_clock_uncertainty
# Schalter, Taster und UART sind asynchron und werden einsynchronisiert
set_false_path -from [get_ports {KEY[*] SW[*] GPIO[*]}]
set_false_path -to   [get_ports {LEDR[*] HEX*[*] GPIO[*]}]
