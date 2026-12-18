// What's new: written by hand (the page is not in the design export), in the
// shape tools/design/import.py gives the other pages' logic.
import { DCLogic, pageData } from '../../runtime.js';
import { subscribe } from '../../actions.js';
import { acceptAll, consentChoice, rejectAll } from '../../../consent.js';

export class PageLogic extends DCLogic {
  componentDidMount() {
    if (consentChoice()) this.setState({ cookieDone: true });
  }
  renderVals() {
    // The product updates, grouped by month by the build (buildWhatsNew).
    const { months = [] } = pageData();
    const subbed = !!(this.state && this.state.subbed);
    return {
      months,
      empty: months.length === 0,
      newsError: (this.state && this.state.newsError) || null,
      newsMessage: (this.state && this.state.newsMessage) || '',
      newsBusy: (this.state && this.state.newsBusy) ? true : null,
      subbed: subbed, notSubbed: !subbed,
      subscribe: (e) => subscribe(this, e),
      cookieShow: !(this.state && this.state.cookieDone),
      cookieAccept: () => { acceptAll(); this.setState({ cookieDone: true }); },
      cookieReject: () => { rejectAll(); this.setState({ cookieDone: true }); }
    };
  }
}
