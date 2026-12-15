int bias = 7;
int scratch;

static void update_scratch(void)
{
    scratch += bias;
}

int add_bias(void)
{
    update_scratch();
    return scratch;
}
